"""Tests for jr/review_loop.py — agent-review loop replacing jr-agent-review.sh."""
from __future__ import annotations

import fcntl
import json
import os
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LOOP_SCRIPT = REPO / "jr" / "review_loop.py"
OUTSIDE_WINDOW = datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc)
INSIDE_WINDOW = datetime(2026, 11, 29, 16, 20, 0, tzinfo=timezone.utc)


def _loop():
    import review_loop
    return review_loop


def _git(cwd: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    p = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True)
    return p.stdout.strip()


def _make_clone(tmp_path: Path, *, with_agent_review: bool = True) -> tuple[Path, Path]:
    """Create a real bare origin repo with `main` and a clean local clone of it."""
    origin = tmp_path / "origin.git"
    origin.mkdir()
    _git(origin, "init", "--bare", "-b", "main")

    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init", "-b", "main")
    _git(seed, "remote", "add", "origin", str(origin))
    (seed / "README.md").write_text("hello\n", encoding="utf-8")
    if with_agent_review:
        (seed / "jr").mkdir(parents=True, exist_ok=True)
        (seed / "jr" / "agent_review.py").write_text("# placeholder\n", encoding="utf-8")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-q", "-m", "init")
    _git(seed, "push", "-q", "origin", "main")

    clone = tmp_path / "review-clone"
    _git(tmp_path, "clone", "-q", str(origin), str(clone))
    return origin, clone


def _make_heal_script(tmp_path: Path) -> Path:
    heal = tmp_path / "fake-heal.sh"
    heal.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    heal.chmod(heal.stat().st_mode | stat.S_IXUSR)
    return heal


def _base_env(tmp_path: Path, clone: Path, heal: Path | None = None) -> dict[str, str]:
    env = {
        "JR_REVIEW_CLONE": str(clone),
        "JR_DELEGATE": str(tmp_path / "delegate.py"),
        "JR_DELEGATE_PYTHON": sys.executable,
        "JR_REVIEW_PYTHON": sys.executable,
        "JR_REVIEW_STATE_DIR": str(tmp_path / "state"),
        "JR_PYTHON": sys.executable,
        "GITHUB_REPOSITORY": "o/r",
    }
    if heal is not None:
        env["JR_HEAL_CMD"] = str(heal)
    return env


def test_held_run_lock_skips_exit_zero(tmp_path, capsys):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    env = _base_env(tmp_path, clone)
    state_dir = Path(env["JR_REVIEW_STATE_DIR"])
    state_dir.mkdir(parents=True, exist_ok=True)
    lock = state_dir / "run.lock"
    called = []
    with open(lock, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rc = mod.run(env=env, now=OUTSIDE_WINDOW, once_runner=lambda *a, **kw: called.append(a))
        fcntl.flock(fh, fcntl.LOCK_UN)
    assert rc == 0
    assert called == []
    assert "skip: previous run still going" in capsys.readouterr().out


def test_inside_daily_window_skips_exit_zero(tmp_path, capsys):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    env = _base_env(tmp_path, clone)
    called = []
    rc = mod.run(env=env, now=INSIDE_WINDOW, once_runner=lambda *a, **kw: called.append(a))
    assert rc == 0
    assert called == []
    assert "skip: jr-daily window" in capsys.readouterr().out


def test_dirty_review_clone_aborts_before_heal_or_review(tmp_path, capsys):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    (clone / "README.md").write_text("dirty\n", encoding="utf-8")
    heal = _make_heal_script(tmp_path)
    env = _base_env(tmp_path, clone, heal=heal)
    events = []
    rc = mod.run(
        env=env,
        now=OUTSIDE_WINDOW,
        heal_runner=lambda cmd, **kw: events.append(("heal", cmd)) or subprocess.CompletedProcess(cmd, 0),
        once_runner=lambda cmd, **kw: events.append(("once", cmd)) or subprocess.CompletedProcess(cmd, 0, "{}", ""),
    )
    assert rc == 1
    assert events == []
    assert "ABORT: review clone dirty" in capsys.readouterr().out


def test_non_fast_forward_main_aborts(tmp_path, capsys):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    (clone / "local_only.txt").write_text("diverge\n", encoding="utf-8")
    _git(clone, "add", "local_only.txt")
    _git(clone, "commit", "-q", "-m", "local commit")
    # Advance origin/main via a second clone so origin/main and clone/main genuinely diverge
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(other))
    (other / "upstream.txt").write_text("upstream\n", encoding="utf-8")
    _git(other, "add", "upstream.txt")
    _git(other, "commit", "-q", "-m", "upstream commit")
    _git(other, "push", "-q", "origin", "main")

    env = _base_env(tmp_path, clone)
    rc = mod.run(env=env, now=OUTSIDE_WINDOW)
    assert rc == 1
    assert "ABORT: main not ff" in capsys.readouterr().out


def test_loop_continues_only_on_json_outcome_reviewed_not_stderr_prose(tmp_path):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    env = _base_env(tmp_path, clone)

    # 1) reviewed -> reviewed -> noop (3 calls total)
    answers = iter([
        (0, json.dumps({"outcome": "reviewed", "pr": 1, "head": "a" * 40, "verdict": "PASS"}), "posted\n"),
        (0, json.dumps({"outcome": "reviewed", "pr": 2, "head": "b" * 40, "verdict": "BLOCK"}), "posted\n"),
        (0, json.dumps({"outcome": "noop", "pr": None, "head": None, "verdict": None}), "posted (subscription lane)\n"),
        (0, json.dumps({"outcome": "reviewed", "pr": 99, "head": "c" * 40, "verdict": "PASS"}), "must not run\n"),
    ])
    calls = []

    def fake_once(cmd, **kw):
        calls.append(cmd)
        rc, out, err = next(answers)
        return subprocess.CompletedProcess(cmd, rc, out, err)

    rc = mod.run(
        env=env,
        now=OUTSIDE_WINDOW,
        once_runner=fake_once,
        gh_runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""),
        sleep=lambda _s: None,
    )
    assert rc == 0
    assert len(calls) == 3
    assert all("--json" in c for c in calls)

    # 2) Prose "posted (subscription lane)" on stderr MUST NOT continue when JSON outcome is busy/fallback_requested/failed
    for outcome in ("busy", "fallback_requested", "failed"):
        calls2 = []
        rc2 = mod.run(
            env=env,
            now=OUTSIDE_WINDOW,
            once_runner=lambda cmd, o=outcome, **kw: calls2.append(cmd) or subprocess.CompletedProcess(
                cmd, 0, json.dumps({"outcome": o, "pr": 5, "head": "a" * 40, "verdict": None}),
                "agent-review: #5 PASS posted (subscription lane)\n",
            ),
            gh_runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""),
            sleep=lambda _s: None,
        )
        assert rc2 == 0
        assert len(calls2) == 1


def test_loop_stops_when_budget_elapses(tmp_path):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    env = {**_base_env(tmp_path, clone), "JR_REVIEW_BUDGET_SECONDS": "1200"}
    clock_vals = iter([0.0, 500.0, 1205.0, 1500.0])
    calls = []

    def fake_once(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(
            cmd, 0, json.dumps({"outcome": "reviewed", "pr": len(calls), "head": "a" * 40, "verdict": "PASS"}), ""
        )

    rc = mod.run(
        env=env,
        now=OUTSIDE_WINDOW,
        once_runner=fake_once,
        gh_runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""),
        monotonic=lambda: next(clock_vals),
        sleep=lambda _s: None,
    )
    assert rc == 0
    assert len(calls) == 2


def test_pre_and_post_review_heal_via_systemd_run_scope_with_five_second_sleep(tmp_path):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    heal = _make_heal_script(tmp_path)
    env = _base_env(tmp_path, clone, heal=heal)
    timeline = []

    def fake_heal(cmd, **kw):
        timeline.append(("heal", cmd))
        return subprocess.CompletedProcess(cmd, 0)

    def fake_sleep(sec):
        timeline.append(("sleep", sec))

    def fake_once(cmd, **kw):
        timeline.append(("once", cmd))
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"outcome": "noop", "pr": None, "head": None, "verdict": None}), "")

    def fake_gh(cmd, **kw):
        timeline.append(("gh", cmd))
        return subprocess.CompletedProcess(cmd, 0)

    rc = mod.run(
        env=env,
        now=OUTSIDE_WINDOW,
        heal_runner=fake_heal,
        once_runner=fake_once,
        gh_runner=fake_gh,
        sleep=fake_sleep,
    )
    assert rc == 0
    kinds_order = [t[0] for t in timeline]
    assert kinds_order == ["heal", "sleep", "once", "gh", "heal"]
    assert timeline[1] == ("sleep", 5)
    for idx in (0, 4):
        cmd = timeline[idx][1]
        assert cmd[:5] == ["systemd-run", "--user", "--scope", "--collect", "--quiet"]
        assert any(arg.startswith("--unit=jr-heal-") for arg in cmd)
        assert cmd[-1] == str(heal)
    assert timeline[3][1] == ["gh", "workflow", "run", "agent-review.yml", "--repo", "o/r", "--ref", "main"]


def test_nonzero_once_still_runs_branch_cleanup_canary_sweep_and_post_heal(tmp_path, capsys):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    _git(clone, "branch", "dasbrow/agent-review-leftover")
    heal = _make_heal_script(tmp_path)
    env = _base_env(tmp_path, clone, heal=heal)
    heals = []
    gh_cmds = []

    rc = mod.run(
        env=env,
        now=OUTSIDE_WINDOW,
        heal_runner=lambda cmd, **kw: heals.append(cmd) or subprocess.CompletedProcess(cmd, 0),
        once_runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 2, "", "once crashed\n"),
        gh_runner=lambda cmd, **kw: gh_cmds.append(cmd) or subprocess.CompletedProcess(cmd, 0),
        sleep=lambda _s: None,
    )
    assert rc == 0
    assert len(heals) == 2
    assert len(gh_cmds) == 1
    branches = _git(clone, "for-each-ref", "--format=%(refname:short)", "refs/heads/").splitlines()
    assert "dasbrow/agent-review-leftover" not in branches
    assert "rc=2 " in capsys.readouterr().out


def test_cleanup_deletes_only_dasbrow_agent_review_branches_in_real_git_repo(tmp_path):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    for br in ("feat/keep", "dasbrow/other-job", "dasbrow/agent-review-111", "dasbrow/agent-review-222"):
        _git(clone, "branch", br)
    env = _base_env(tmp_path, clone)
    rc = mod.run(
        env=env,
        now=OUTSIDE_WINDOW,
        once_runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, json.dumps({"outcome": "noop"}), ""),
        gh_runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0),
        sleep=lambda _s: None,
    )
    assert rc == 0
    branches = set(_git(clone, "for-each-ref", "--format=%(refname:short)", "refs/heads/").splitlines())
    assert {"main", "feat/keep", "dasbrow/other-job"} <= branches
    assert "dasbrow/agent-review-111" not in branches
    assert "dasbrow/agent-review-222" not in branches


def test_dry_run_skips_heal_and_canary_passes_dry_run_flag_and_stops_after_one_pass(tmp_path):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    heal = _make_heal_script(tmp_path)
    env = _base_env(tmp_path, clone, heal=heal)
    heals, gh_cmds, sleeps, once_cmds = [], [], [], []

    rc = mod.run(
        dry_run=True,
        env=env,
        now=OUTSIDE_WINDOW,
        heal_runner=lambda cmd, **kw: heals.append(cmd) or subprocess.CompletedProcess(cmd, 0),
        once_runner=lambda cmd, **kw: once_cmds.append(cmd) or subprocess.CompletedProcess(
            cmd, 0, json.dumps({"outcome": "dry_run", "pr": 10, "head": "a" * 40, "verdict": None}), ""
        ),
        gh_runner=lambda cmd, **kw: gh_cmds.append(cmd) or subprocess.CompletedProcess(cmd, 0),
        sleep=lambda s: sleeps.append(s),
    )
    assert rc == 0
    assert heals == []
    assert gh_cmds == []
    assert sleeps == []
    assert len(once_cmds) == 1
    assert "--dry-run" in once_cmds[0] and "--json" in once_cmds[0]


def test_stripped_env_vars_never_leak_to_once_subprocess(tmp_path):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    (clone / "jr" / "agent_review.py").write_text(
        "import json, os, sys\n"
        "leaked = [k for k in ('PYTHONPATH', 'ANTHROPIC_API_KEY', 'GROQ_API_KEY', 'OPENROUTER_API_KEY') if k in os.environ]\n"
        "if leaked:\n"
        "    sys.stderr.write('LEAKED=' + ','.join(leaked) + '\\n')\n"
        "    sys.exit(9)\n"
        "print(json.dumps({'outcome': 'noop', 'pr': None, 'head': None, 'verdict': None}))\n",
        encoding="utf-8",
    )
    _git(clone, "add", "jr/agent_review.py")
    _git(clone, "commit", "-q", "-m", "env probe")
    _git(clone, "push", "-q", "origin", "main")

    env = {
        **_base_env(tmp_path, clone),
        "PYTHONPATH": "/leaked/path",
        "ANTHROPIC_API_KEY": "sk-ant-leak",
        "GROQ_API_KEY": "gsk-leak",
        "OPENROUTER_API_KEY": "sk-or-leak",
    }
    captured = []
    rc = mod.run(
        dry_run=True,
        env=env,
        now=OUTSIDE_WINDOW,
        out=type("_Buf", (), {"write": lambda self, s: captured.append(s), "flush": lambda self: None})(),
    )
    joined = "".join(captured)
    assert rc == 0
    assert "LEAKED=" not in joined
    assert "rc=0 " in joined


def test_failed_systemd_run_logs_warning_and_continues_review_loop(tmp_path, capsys):
    mod = _loop()
    _, clone = _make_clone(tmp_path)
    heal = _make_heal_script(tmp_path)
    env = _base_env(tmp_path, clone, heal=heal)
    once_calls = []

    def failing_heal(cmd, **kw):
        raise OSError("systemd-run not found")

    rc = mod.run(
        env=env,
        now=OUTSIDE_WINDOW,
        heal_runner=failing_heal,
        once_runner=lambda cmd, **kw: once_calls.append(cmd) or subprocess.CompletedProcess(
            cmd, 0, json.dumps({"outcome": "noop"}), ""
        ),
        gh_runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0),
        sleep=lambda _s: None,
    )
    assert rc == 0
    assert len(once_calls) == 1
    assert "heal launcher could not be started in a scope" in capsys.readouterr().out


def test_review_loop_isolated_mode_help():
    p = subprocess.run([sys.executable, "-I", str(LOOP_SCRIPT), "--help"], capture_output=True, text=True)
    assert p.returncode == 0
    assert "--dry-run" in p.stdout
