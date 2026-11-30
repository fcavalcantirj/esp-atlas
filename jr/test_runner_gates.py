"""Tests for jr/runner_gates.py — shared runner gates (tick lock, thermal limit, jr-daily window,
JSON verdict extraction, optional room notifications) and scripts/jr-tick.sh parity.
"""
from __future__ import annotations

import ast
import fcntl
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
GATES_SCRIPT = REPO / "jr" / "runner_gates.py"
TICK_SCRIPT = REPO / "scripts" / "jr-tick.sh"

COVERED_GATE_FILES = (
    "scripts/jr-tick.sh",
    "jr/build_targets_runner.py",
    "jr/heal_supervisor.py",
    "jr/review_loop.py",
)

GATE_LITERAL_RE = re.compile(
    r"(?<!\d)(78000|1540|1700)(?!\d)|/tmp/jr-tick\.lock|/sys/class/thermal/thermal_zone0/temp"
)


def _gates():
    import runner_gates
    return runner_gates


def _docstrings(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                ids.add(id(first.value))
    return ids


def stray_gate_literals(path: str, root: Path = REPO) -> list[str]:
    text = (root / path).read_text(encoding="utf-8")
    if path.endswith(".py"):
        tree = ast.parse(text)
        docs = _docstrings(tree)
        hits = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and id(node) not in docs:
                if isinstance(node.value, str) and GATE_LITERAL_RE.search(node.value):
                    hits.append(f"{path}:{node.lineno} {node.value!r}")
                elif isinstance(node.value, int) and not isinstance(node.value, bool) and node.value in (78000, 1540, 1700):
                    hits.append(f"{path}:{node.lineno} {node.value!r}")
        return hits
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        code = line.split("#", 1)[0]
        if GATE_LITERAL_RE.search(code):
            hits.append(f"{path}:{lineno} {code.strip()!r}")
    return hits


def _ensure_flock_on_path(tmp_path: Path, env: dict[str, str]) -> dict[str, str]:
    """Use the system `flock` when present (Linux CI / runner); on hosts lacking it (macOS), provide
    a minimal real-fcntl.flock shim so the lock-contention test still exercises kernel locking."""
    if shutil.which("flock"):
        return env
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    shim = bindir / "flock"
    shim.write_text(
        f"#!{sys.executable}\n"
        "import fcntl, os, subprocess, sys\n"
        "args = sys.argv[1:]\n"
        "exit_code = 1\n"
        "while args and args[0].startswith('-'):\n"
        "    opt = args.pop(0)\n"
        "    if opt == '-E':\n"
        "        exit_code = int(args.pop(0))\n"
        "lock_path = args.pop(0)\n"
        "fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o666)\n"
        "try:\n"
        "    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
        "except BlockingIOError:\n"
        "    sys.exit(exit_code)\n"
        "sys.exit(subprocess.call(args, pass_fds=(fd,)))\n",
        encoding="utf-8",
    )
    shim.chmod(shim.stat().st_mode | stat.S_IXUSR)
    out = dict(env)
    out["PATH"] = f"{bindir}:{out.get('PATH', '')}"
    return out


def test_thermal_below_threshold_passes(tmp_path):
    rg = _gates()
    tf = tmp_path / "temp"
    tf.write_text("65000\n", encoding="utf-8")
    ok, temp_mc, limit_mc = rg.check_thermal(env={"JR_THERMAL_FILE": str(tf)})
    assert ok is True
    assert temp_mc == 65000
    assert limit_mc == rg.DEFAULT_MAX_TEMP_MC == 78000


def test_thermal_equal_threshold_passes(tmp_path):
    rg = _gates()
    tf = tmp_path / "temp"
    tf.write_text("78000\n", encoding="utf-8")
    ok, temp_mc, limit_mc = rg.check_thermal(env={"JR_THERMAL_FILE": str(tf)})
    assert ok is True
    assert temp_mc == 78000
    assert limit_mc == 78000


def test_thermal_above_threshold_blocked_and_honors_env_overrides(tmp_path):
    rg = _gates()
    tf = tmp_path / "temp"
    tf.write_text("78001\n", encoding="utf-8")
    ok, temp_mc, limit_mc = rg.check_thermal(env={"JR_THERMAL_FILE": str(tf)})
    assert (ok, temp_mc, limit_mc) == (False, 78001, 78000)

    tf.write_text("70001\n", encoding="utf-8")
    ok2, temp2, limit2 = rg.check_thermal(env={"JR_THERMAL_FILE": str(tf), "JR_MAX_TEMP_MC": "70000"})
    assert (ok2, temp2, limit2) == (False, 70001, 70000)

    ok3, temp3, limit3 = rg.check_thermal(env={"JR_THERMAL_FILE": str(tf), "JR_MAX_TEMP_MC": "75000"})
    assert (ok3, temp3, limit3) == (True, 70001, 75000)


def test_thermal_missing_or_corrupt_file_fails_open(tmp_path):
    rg = _gates()
    missing = tmp_path / "does-not-exist"
    ok, temp_mc, limit_mc = rg.check_thermal(env={"JR_THERMAL_FILE": str(missing)})
    assert ok is True and temp_mc is None and limit_mc == 78000

    corrupt = tmp_path / "corrupt"
    corrupt.write_text("not-a-number\n", encoding="utf-8")
    ok2, temp2, limit2 = rg.check_thermal(env={"JR_THERMAL_FILE": str(corrupt), "JR_MAX_TEMP_MC": "bad"})
    assert ok2 is True and temp2 is None and limit2 == 78000


def test_in_daily_window_exact_utc_boundaries_and_non_utc_offset():
    rg = _gates()
    utc = timezone.utc
    assert rg.in_daily_window(datetime(2026, 11, 29, 15, 39, 59, tzinfo=utc)) is False
    assert rg.in_daily_window(datetime(2026, 11, 29, 15, 40, 0, tzinfo=utc)) is True
    assert rg.in_daily_window(datetime(2026, 11, 29, 16, 20, 0, tzinfo=utc)) is True
    assert rg.in_daily_window(datetime(2026, 11, 29, 17, 0, 59, tzinfo=utc)) is True
    assert rg.in_daily_window(datetime(2026, 11, 29, 17, 1, 0, tzinfo=utc)) is False

    minus3 = timezone(timedelta(hours=-3))
    assert rg.in_daily_window(datetime(2026, 11, 29, 12, 39, 59, tzinfo=minus3)) is False
    assert rg.in_daily_window(datetime(2026, 11, 29, 12, 40, 0, tzinfo=minus3)) is True
    assert rg.in_daily_window(datetime(2026, 11, 29, 14, 0, 0, tzinfo=minus3)) is True
    assert rg.in_daily_window(datetime(2026, 11, 29, 14, 1, 0, tzinfo=minus3)) is False


def test_try_lock_mutual_exclusion_and_release(tmp_path):
    rg = _gates()
    lock = tmp_path / "sub" / "run.lock"
    fd1 = rg.try_lock(lock)
    assert isinstance(fd1, int)
    try:
        assert rg.try_lock(lock) is None
    finally:
        rg.release_lock(fd1)
    fd2 = rg.try_lock(lock)
    assert isinstance(fd2, int)
    rg.release_lock(fd2)


def test_try_lock_fd_inherited_by_child_until_child_exits(tmp_path):
    rg = _gates()
    lock = tmp_path / "inherit.lock"
    ready = tmp_path / "ready"
    go = tmp_path / "go"
    fd = rg.try_lock(lock)
    assert fd is not None
    child_code = (
        "from pathlib import Path; import time, sys\n"
        "Path(sys.argv[1]).write_text('ready')\n"
        "deadline = time.monotonic() + 10\n"
        "while not Path(sys.argv[2]).exists() and time.monotonic() < deadline:\n"
        "    time.sleep(0.02)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", child_code, str(ready), str(go)],
        pass_fds=(fd,),
        start_new_session=True,
    )
    # Parent closes its copy of fd; child must keep the kernel lock alive.
    rg.release_lock(fd)
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert ready.exists()
        assert rg.is_locked(lock) is True
        assert rg.try_lock(lock) is None
        go.write_text("exit")
        assert proc.wait(timeout=5) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
    assert rg.is_locked(lock) is False
    fd_after = rg.try_lock(lock)
    assert fd_after is not None
    rg.release_lock(fd_after)


def test_is_locked_non_holding_probe(tmp_path):
    rg = _gates()
    lock = tmp_path / "delegate.lock"
    assert rg.is_locked(lock) is False
    # Probing must NOT leave the lock held.
    assert rg.is_locked(lock) is False
    with open(lock, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert rg.is_locked(lock) is True
        fcntl.flock(fh, fcntl.LOCK_UN)
    assert rg.is_locked(lock) is False


def test_tick_lock_path_default_and_env_override():
    rg = _gates()
    assert rg.tick_lock_path({}) == Path(rg.DEFAULT_TICK_LOCK)
    assert rg.tick_lock_path({"JR_LOCK": ""}) == Path(rg.DEFAULT_TICK_LOCK)
    assert rg.tick_lock_path({"JR_LOCK": "/var/tmp/custom.lock"}) == Path("/var/tmp/custom.lock")


def test_last_json_object_single_multiline_noise_and_corrupt():
    rg = _gates()
    assert rg.last_json_object('{"verdict": "PASS"}') == {"verdict": "PASS"}
    pretty = 'log line\n{"first": 1}\nmore {not json} noise\n{\n  "verdict": "FAIL",\n  "branch": "jr/heal-abc"\n}\ntrailer\n'
    assert rg.last_json_object(pretty) == {"verdict": "FAIL", "branch": "jr/heal-abc"}
    assert rg.last_json_object("no json here") is None
    assert rg.last_json_object("{broken") is None
    assert rg.last_json_object("") is None
    assert rg.last_json_object("[1, 2, 3]") is None


def test_post_room_configured_success_failure_and_unconfigured_noop(capsys):
    rg = _gates()
    calls = []

    def ok_runner(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    assert rg.post_room("hello", env={}, runner=ok_runner) is False
    assert calls == []
    assert capsys.readouterr().err == ""

    assert rg.post_room("hello", env={"JR_SOLVR": "/bin/fake-solvr"}, runner=ok_runner) is False
    assert calls == []

    env = {"JR_SOLVR": "/bin/fake-solvr", "JR_ROOM": "example-room"}
    assert rg.post_room("hello world", env=env, runner=ok_runner) is True
    assert calls == [["bash", "/bin/fake-solvr", "room-message", "example-room", "hello world"]]

    def fail_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="network down")

    assert rg.post_room("hello", env=env, runner=fail_runner) is False
    assert "room post failed" in capsys.readouterr().err.lower()

    def boom_runner(cmd, **kwargs):
        raise OSError("missing binary")

    assert rg.post_room("hello", env=env, runner=boom_runner) is False
    assert "room post failed" in capsys.readouterr().err.lower()


def test_cli_isolated_mode_subcommands(tmp_path):
    tf = tmp_path / "temp"
    tf.write_text("70000\n", encoding="utf-8")
    env = {**os.environ, "JR_THERMAL_FILE": str(tf), "JR_MAX_TEMP_MC": "78000", "JR_LOCK": str(tmp_path / "t.lock")}

    p_ok = subprocess.run([sys.executable, "-I", str(GATES_SCRIPT), "check-thermal"], env=env, capture_output=True, text=True)
    assert p_ok.returncode == 0

    tf.write_text("79000\n", encoding="utf-8")
    p_hot = subprocess.run([sys.executable, "-I", str(GATES_SCRIPT), "check-thermal"], env=env, capture_output=True, text=True)
    assert p_hot.returncode == 76
    assert "79" in p_hot.stderr and "78" in p_hot.stderr

    p_lock = subprocess.run([sys.executable, "-I", str(GATES_SCRIPT), "tick-lock-path"], env=env, capture_output=True, text=True)
    assert p_lock.returncode == 0
    assert p_lock.stdout.strip() == str(tmp_path / "t.lock")

    p_in = subprocess.run([sys.executable, "-I", str(GATES_SCRIPT), "in-daily-window", "--now", "2026-11-29T16:20:00Z"],
                          capture_output=True, text=True)
    assert p_in.returncode == 0

    p_out = subprocess.run([sys.executable, "-I", str(GATES_SCRIPT), "in-daily-window", "--now", "2026-11-29T17:01:00Z"],
                           capture_output=True, text=True)
    assert p_out.returncode == 1


def test_jr_tick_sh_subprocess_parity_thermal_and_lock(tmp_path):
    tf = tmp_path / "temp"
    tf.write_text("79000\n", encoding="utf-8")
    lock = tmp_path / "tick.lock"
    base_env = {
        **os.environ,
        "JR_NO_SELF_UPDATE": "1",
        "JR_PYTHON": sys.executable,
        "JR_THERMAL_FILE": str(tf),
        "JR_LOCK": str(lock),
    }

    p_hot = subprocess.run(["bash", str(TICK_SCRIPT), "--dry-run", "--no-telegram"],
                           env=base_env, capture_output=True, text=True)
    assert p_hot.returncode == 76
    assert "SoC at 79" in p_hot.stderr

    tf.write_text("60000\n", encoding="utf-8")
    lock_env = _ensure_flock_on_path(tmp_path, base_env)
    with open(lock, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        p_locked = subprocess.run(["bash", str(TICK_SCRIPT), "--dry-run", "--no-telegram"],
                                  env=lock_env, capture_output=True, text=True)
        fcntl.flock(fh, fcntl.LOCK_UN)
    assert p_locked.returncode == 75


def test_no_gate_literals_outside_runner_gates(tmp_path):
    rg = _gates()
    assert rg.DEFAULT_MAX_TEMP_MC == 78000
    assert rg.DEFAULT_TICK_LOCK == "/tmp/jr-tick.lock"
    assert rg.DEFAULT_THERMAL_FILE == "/sys/class/thermal/thermal_zone0/temp"
    assert rg.DAILY_WINDOW_START == (15, 40)
    assert rg.DAILY_WINDOW_END == (17, 0)

    for rel in COVERED_GATE_FILES:
        assert stray_gate_literals(rel) == []

    # Verify the scanner detects violations and ignores comments/docstrings.
    (tmp_path / "bad.py").write_text(
        '"""78000 /tmp/jr-tick.lock 1540 1700"""\n'
        'LIMIT = 78000\n'
        'LOCK = "/tmp/jr-tick.lock"\n'
        'THERMAL = "/sys/class/thermal/thermal_zone0/temp"\n'
        'WIN = (1540, 1700)\n',
        encoding="utf-8",
    )
    hits_py = stray_gate_literals("bad.py", tmp_path)
    assert len(hits_py) == 5

    (tmp_path / "bad.sh").write_text(
        "# comment 78000 /tmp/jr-tick.lock 1540 1700\n"
        "MAX=78000\n"
        "LOCK=/tmp/jr-tick.lock\n",
        encoding="utf-8",
    )
    hits_sh = stray_gate_literals("bad.sh", tmp_path)
    assert len(hits_sh) == 2
