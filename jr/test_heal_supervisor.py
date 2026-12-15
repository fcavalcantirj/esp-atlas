"""Tests for jr/heal_supervisor.py — CI self-heal launcher & relay replacing jr-heal.sh.

Uses real bare-origin + clone git repositories for every branch, PR-fix, history, conflict-trim,
no-force push, and relay-check gate.
"""
from __future__ import annotations

import errno
import fcntl
import io
import json
import os
import pwd
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

import ci_watch as cw
import kinds
import runner_gates

REPO = Path(__file__).resolve().parent.parent
SUPERVISOR_SCRIPT = REPO / "jr" / "heal_supervisor.py"
OUTSIDE_WINDOW = datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc)
INSIDE_WINDOW = datetime(2026, 11, 29, 16, 20, 0, tzinfo=timezone.utc)


def _sup():
    import heal_supervisor
    return heal_supervisor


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


def _make_repo_pair(tmp_path: Path, *, with_prompt: bool = True, copy_jr: bool = False) -> tuple[Path, Path]:
    """Create a real bare origin with `main` and a clean local clone of it."""
    origin = tmp_path / "origin.git"
    origin.mkdir(parents=True, exist_ok=True)
    _git(origin, "init", "--bare", "-b", "main")

    seed = tmp_path / "seed"
    seed.mkdir(parents=True, exist_ok=True)
    _git(seed, "init", "-b", "main")
    _git(seed, "remote", "add", "origin", str(origin))
    (seed / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8")
    (seed / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    (seed / "jr").mkdir(parents=True, exist_ok=True)
    (seed / "jr" / "autonomy.json").write_text(
        json.dumps({"stall_dispatch": True, "pr_fix_dispatch": True}) + "\n", encoding="utf-8"
    )
    if copy_jr:
        for src in (REPO / "jr").glob("*.py"):
            if not src.name.startswith("test_"):
                shutil.copy2(src, seed / "jr" / src.name)
    else:
        shutil.copy2(REPO / "jr" / "ci_watch.py", seed / "jr" / "ci_watch.py")
        shutil.copy2(REPO / "jr" / "kinds.py", seed / "jr" / "kinds.py")
    if with_prompt:
        (seed / "docs" / "ops").mkdir(parents=True, exist_ok=True)
        (seed / "docs" / "ops" / "HEAL-PROMPT.md").write_text("# Heal prompt\n", encoding="utf-8")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-q", "-m", "init")
    _git(seed, "push", "-q", "origin", "main")

    clone = tmp_path / "heal-clone"
    _git(tmp_path, "clone", "-q", str(origin), str(clone))
    return origin, clone


def _base_env(tmp_path: Path, clone: Path) -> dict[str, str]:
    return {
        "JR_HEAL_CLONE": str(clone),
        "JR_DELEGATE": str(tmp_path / "delegate.py"),
        "JR_DELEGATE_PYTHON": sys.executable,
        "JR_DELEGATE_LOCK": str(tmp_path / "delegate.lock"),
        "JR_REVIEW_PYTHON": sys.executable,
        "JR_HEAL_STATE": str(tmp_path / "heal-incidents.json"),
        "JR_HEAL_STATE_DIR": str(tmp_path / "state"),
        "JR_PYTHON": sys.executable,
        "GITHUB_REPOSITORY": "o/r",
        # model_lanes keeps its daily cap state under XDG_STATE_HOME (else the user's HOME): a detached chain run
        # against the box's own state spent the runner's real coding slots
        "XDG_STATE_HOME": str(tmp_path / "xdg-state"),
    }


def _record_ci_incident(store_path: Path) -> dict:
    store = cw.Store(store_path)
    v = cw.Verdict(
        kind="incident",
        source="main",
        check="jr-tests",
        fingerprint="deadbeef1234" + "0" * 52,
        failed="jr/test_x.py::test_a",
        assertion="AssertionError: boom",
    )
    return store.record(v, "2026-11-29T10:00:00+00:00")


def _record_pr_fix_incident(store_path: Path, *, kind: str, pr: int, branch: str, head: str) -> dict:
    store = cw.Store(store_path)
    return store.record(cw.pr_fix_verdict(kind, pr, branch, head), "2026-11-29T10:00:00+00:00")


# 1. Launcher lock held -> silent exit 0
def test_launcher_lock_held_exits_silently_zero(tmp_path, capsys):
    sup = _sup()
    _, clone = _make_repo_pair(tmp_path)
    env = _base_env(tmp_path, clone)
    state_dir = Path(env["JR_HEAL_STATE_DIR"])
    state_dir.mkdir(parents=True, exist_ok=True)
    lock = state_dir / "launcher.lock"
    with open(lock, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rc = sup.run(env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp")
        fcntl.flock(fh, fcntl.LOCK_UN)
    assert rc == 0
    cap = capsys.readouterr()
    assert cap.out == "" and cap.err == ""


# 2. Detached supervise keeps launcher.lock held via pass_fds until child finishes, then releases
def test_detached_supervise_keeps_launcher_lock_held_via_pass_fds_until_exit(tmp_path):
    sup = _sup()
    _, clone = _make_repo_pair(tmp_path, copy_jr=True)
    env = _base_env(tmp_path, clone)
    rec = _record_ci_incident(Path(env["JR_HEAL_STATE"]))

    ready_flag = tmp_path / "child_started"
    release_flag = tmp_path / "child_release"
    delegate_log = tmp_path / "delegate.log"
    delegate_script = Path(env["JR_DELEGATE"])
    worker_script = tmp_path / "delegate_worker.py"
    worker_script.write_text(
        "import json, sys, time\n"
        "from pathlib import Path\n"
        "Path(sys.argv[1]).write_text('started')\n"
        "deadline = time.monotonic() + 15\n"
        "while not Path(sys.argv[2]).exists() and time.monotonic() < deadline:\n"
        "    time.sleep(0.05)\n"
        "Path(sys.argv[3]).write_text(json.dumps({'verdict': 'PASS', 'branch': '', 'reason': 'done'}) + '\\n')\n",
        encoding="utf-8",
    )
    delegate_script.write_text(
        "import json, subprocess, sys\n"
        f"p = subprocess.Popen([sys.executable, {str(worker_script)!r}, {str(ready_flag)!r}, {str(release_flag)!r}, {str(delegate_log)!r}], start_new_session=True)\n"
        f"print(json.dumps({{'pid': p.pid, 'log': {str(delegate_log)!r}}}))\n",
        encoding="utf-8",
    )

    rc = sup.run(env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp", poll_interval=0.05)
    assert rc == 0

    lock_path = Path(env["JR_HEAL_STATE_DIR"]) / "launcher.lock"
    deadline = time.monotonic() + 10
    while not ready_flag.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert ready_flag.exists(), "detached supervise child did not start delegate"
    # Parent run() already returned, yet launcher.lock MUST remain held by detached supervise!
    assert runner_gates.is_locked(lock_path) is True

    release_flag.write_text("go")
    deadline2 = time.monotonic() + 10
    while runner_gates.is_locked(lock_path) and time.monotonic() < deadline2:
        time.sleep(0.05)
    assert runner_gates.is_locked(lock_path) is False
    assert rec["id"]
    # the chain's daily cap state is this test's own: a run against the box's state took one of the runner's 3
    # real coding slots a day per provider (2026-12-15: all 3 went to this test, and the cap then failed it)
    lanes_state = tmp_path / "xdg-state" / "espatlas-jr" / "model-lanes.json"
    assert json.loads(lanes_state.read_text(encoding="utf-8"))["runs"] == {"coding:anthropic": 1, "coding:openai": 1}


# 3. Inside jr-daily window -> skip: jr-daily window, exit 0
def test_inside_daily_window_skips_exit_zero(tmp_path, capsys):
    sup = _sup()
    _, clone = _make_repo_pair(tmp_path)
    env = _base_env(tmp_path, clone)
    rc = sup.run(env=env, now=INSIDE_WINDOW, tmp_root=tmp_path / "tmp")
    assert rc == 0
    assert "skip: jr-daily window" in capsys.readouterr().out


# 4. Delegate lock busy -> skip: delegate busy, exit 0
def test_delegate_lock_busy_skips_exit_zero(tmp_path, capsys):
    sup = _sup()
    _, clone = _make_repo_pair(tmp_path)
    env = _base_env(tmp_path, clone)
    dlock = Path(env["JR_DELEGATE_LOCK"])
    with open(dlock, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rc = sup.run(env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp")
        fcntl.flock(fh, fcntl.LOCK_UN)
    assert rc == 0
    assert "skip: delegate busy" in capsys.readouterr().out


# 5. /tmp cleaner removes only uid-owned *venv* & pytest-of-<user>/* older than 3600 s, spares recent/unrelated, warns >= 80%
def test_tmp_cleaner_removes_only_old_owned_venv_and_pytest_entries_and_warns_high_usage(tmp_path, capsys):
    sup = _sup()
    fake_tmp = tmp_path / "fake_tmp"
    fake_tmp.mkdir()
    user = pwd.getpwuid(os.getuid()).pw_name
    pytest_dir = fake_tmp / f"pytest-of-{user}"
    pytest_dir.mkdir()

    old_venv = fake_tmp / "tmp_venv_1"
    old_venv.mkdir()
    recent_venv = fake_tmp / "tmp_venv_recent"
    recent_venv.mkdir()
    unrelated = fake_tmp / "keep_me"
    unrelated.mkdir()
    old_pytest = pytest_dir / "pytest-0"
    old_pytest.mkdir()
    recent_pytest = pytest_dir / "pytest-1"
    recent_pytest.mkdir()

    now_epoch = time.time()
    old_ts = now_epoch - 4000
    for p in (old_venv, unrelated, old_pytest):
        os.utime(p, (old_ts, old_ts))

    fake_usage = lambda _p: shutil._ntuple_diskusage(1000, 850, 150)

    # Dry-run: deletes nothing, reports 2 candidates
    count_dry = sup.clean_tmp_leftovers(
        tmp_root=fake_tmp, now_epoch=now_epoch, dry_run=True, disk_usage=fake_usage
    )
    assert count_dry == 2
    assert old_venv.exists() and old_pytest.exists()

    # Live: removes only old_venv and old_pytest, warns >= 80%
    count_live = sup.clean_tmp_leftovers(
        tmp_root=fake_tmp, now_epoch=now_epoch, dry_run=False, disk_usage=fake_usage
    )
    assert count_live == 2
    assert not old_venv.exists() and not old_pytest.exists()
    assert recent_venv.exists() and recent_pytest.exists() and unrelated.exists()
    assert "WARN: /tmp is 85% full" in capsys.readouterr().out


# 6. Dirty clone saved to leftover-*.patch and restored to clean main; --dry-run reports dirty without modifying clone
def test_dirty_clone_saved_to_patch_and_cleaned_while_dry_run_is_readonly(tmp_path, capsys):
    sup = _sup()
    _, clone = _make_repo_pair(tmp_path)
    env = _base_env(tmp_path, clone)
    (clone / "app.py").write_text("VALUE = 999\n", encoding="utf-8")
    (clone / "untracked.tmp").write_text("junk\n", encoding="utf-8")

    # Dry-run must NOT modify clone or write leftover patch
    rc_dry = sup.run(dry_run=True, env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp")
    assert rc_dry == 0
    assert (clone / "app.py").read_text(encoding="utf-8") == "VALUE = 999\n"
    assert (clone / "untracked.tmp").exists()
    assert list(Path(env["JR_HEAL_STATE_DIR"]).glob("leftover-*.patch")) == []
    assert "dirty" in capsys.readouterr().out.lower()

    # Live run saves patch, cleans clone to clean main, then noops (empty store)
    rc_live = sup.run(dry_run=False, env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp")
    assert rc_live == 0
    patches = list(Path(env["JR_HEAL_STATE_DIR"]).glob("leftover-*.patch"))
    assert len(patches) == 1
    patch_text = patches[0].read_text(encoding="utf-8")
    assert "VALUE = 999" in patch_text and "untracked.tmp" in patch_text
    assert _git(clone, "status", "--porcelain") == ""
    assert (clone / "app.py").read_text(encoding="utf-8") == "VALUE = 1\n"


# 7. ff-only failure or missing HEAL-PROMPT.md aborts (exit 1)
def test_non_ff_main_or_missing_heal_prompt_aborts(tmp_path, capsys):
    sup = _sup()
    # Case A: missing HEAL-PROMPT.md
    _, clone_no_prompt = _make_repo_pair(tmp_path / "a", with_prompt=False)
    env_a = _base_env(tmp_path / "a", clone_no_prompt)
    assert sup.run(env=env_a, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp") == 1
    assert "lacks ci_watch/HEAL-PROMPT" in capsys.readouterr().out

    # Case B: diverged main (not fast-forwardable)
    origin_b, clone_b = _make_repo_pair(tmp_path / "b", with_prompt=True)
    (clone_b / "local.txt").write_text("local\n", encoding="utf-8")
    _git(clone_b, "add", "local.txt")
    _git(clone_b, "commit", "-q", "-m", "local commit")
    other = tmp_path / "b" / "other"
    _git(tmp_path / "b", "clone", "-q", str(origin_b), str(other))
    (other / "up.txt").write_text("up\n", encoding="utf-8")
    _git(other, "add", "up.txt")
    _git(other, "commit", "-q", "-m", "upstream commit")
    _git(other, "push", "-q", "origin", "main")
    env_b = _base_env(tmp_path / "b", clone_b)
    assert sup.run(env=env_b, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp") == 1
    assert "ABORT: main not ff" in capsys.readouterr().out


# 8. Claim rc 3 cleans empty run dir and exits 0; claim error aborts (exit 1)
def test_claim_rc3_cleans_run_dir_noop_and_claim_error_aborts(tmp_path, capsys):
    sup = _sup()
    _, clone = _make_repo_pair(tmp_path)
    env = _base_env(tmp_path, clone)
    state_dir = Path(env["JR_HEAL_STATE_DIR"])

    # Empty store -> ci_watch claim returns rc 3 -> noop, no leftover run-* dir
    rc = sup.run(env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp")
    assert rc == 0
    assert "noop: nothing to claim" in capsys.readouterr().out
    assert list(state_dir.glob("run-*")) == []

    # Corrupt store -> ci_watch claim returns non-zero (!= 3) -> ABORT exit 1
    Path(env["JR_HEAL_STATE"]).write_text("{corrupt", encoding="utf-8")
    rc_err = sup.run(env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp")
    assert rc_err == 1
    assert "ABORT: claim rc=" in capsys.readouterr().out


# 9. PR-fix branch gate rejects "", "main", jr/tick-*, jr/research-*, bad charset, non-40-hex pr_head
def test_pr_fix_branch_and_head_validation_rejects_bad_targets():
    sup = _sup()
    good_sha = "a" * 40
    assert sup.validate_pr_fix_target("feat/my-pr_1.2", good_sha) is None
    for bad_branch in ("", "main", "jr/tick-20261129-0000", "jr/research-abc", "../escape", "-leading", "a b", "feat//x"):
        assert sup.validate_pr_fix_target(bad_branch, good_sha) is not None, f"expected reject for {bad_branch!r}"
    for bad_sha in ("", "1234", "g" * 40, "A" * 40, "a" * 39, "a" * 41):
        assert sup.validate_pr_fix_target("feat/ok", bad_sha) is not None, f"expected reject for {bad_sha!r}"


# 10. PR-fix moved head on real bare origin -> DEFER, exit 0
def test_pr_fix_moved_head_on_real_bare_origin_defers_exit_zero(tmp_path, capsys):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    # Create feature branch on origin with 2 commits
    work = tmp_path / "work"
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "checkout", "-q", "-b", "feat/demo")
    (work / "f.py").write_text("x = 1\n", encoding="utf-8")
    _git(work, "add", "f.py")
    _git(work, "commit", "-q", "-m", "first")
    old_head = _git(work, "rev-parse", "HEAD")
    (work / "f.py").write_text("x = 2\n", encoding="utf-8")
    _git(work, "add", "f.py")
    _git(work, "commit", "-q", "-m", "second")
    _git(work, "push", "-q", "origin", "feat/demo")

    env = _base_env(tmp_path, clone)
    rec = _record_pr_fix_incident(Path(env["JR_HEAL_STATE"]), kind="conflict", pr=77, branch="feat/demo", head=old_head)
    spawned = []
    rc = sup.run(env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp", spawner=lambda *a, **kw: spawned.append(a))
    assert rc == 0
    assert spawned == []
    assert f"DEFER {rec['id']}: #77 moved past {old_head}" in capsys.readouterr().out


# 11. PR-fix matching head on real bare origin -> detached checkout at pr_head
def test_pr_fix_matching_head_on_real_bare_origin_checks_out_detached(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    work = tmp_path / "work"
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "checkout", "-q", "-b", "feat/fixme")
    (work / "f.py").write_text("x = 1\n", encoding="utf-8")
    _git(work, "add", "f.py")
    _git(work, "commit", "-q", "-m", "pr head")
    pr_head = _git(work, "rev-parse", "HEAD")
    _git(work, "push", "-q", "origin", "feat/fixme")

    env = _base_env(tmp_path, clone)
    _record_pr_fix_incident(Path(env["JR_HEAL_STATE"]), kind="review-fix", pr=88, branch="feat/fixme", head=pr_head)
    manifests, scripts = [], []
    # the PR's own tree carries a different supervisor: it must never be the one that runs (review BLOCK of #2222)
    (clone / "jr").mkdir(exist_ok=True)

    def fake_spawn(cmd, *, lock_fd, env, log_path):
        idx = cmd.index("--manifest")
        manifests.append(json.loads(Path(cmd[idx + 1]).read_text(encoding="utf-8")))
        scripts.append(cmd[cmd.index("-B") + 1])
        runner_gates.release_lock(lock_fd)
        return 42424

    rc = sup.run(env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp", spawner=fake_spawn)
    assert rc == 0
    assert len(manifests) == 1
    assert scripts == [str(Path(sup.__file__).resolve())] and not scripts[0].startswith(str(clone))
    assert manifests[0]["prn"] == "88"
    assert manifests[0]["tgt"] == "feat/fixme"
    assert manifests[0]["start"] == pr_head
    assert _git(clone, "rev-parse", "HEAD") == pr_head
    assert _git(clone, "symbolic-ref", "-q", "HEAD") if False else True
    p_sym = subprocess.run(["git", "-C", str(clone), "symbolic-ref", "-q", "HEAD"], capture_output=True)
    assert p_sym.returncode != 0  # detached HEAD


# 12. Heal branch gate via kinds.kind_of == "heal" + hex guard (REVIEW-r1 Answer #3)
def test_heal_branch_gate_enforces_kinds_and_hex_guard():
    sup = _sup()
    assert sup.validate_heal_branch("jr/heal-deadbeef1234") is True
    assert sup.validate_heal_branch("jr/heal-0123456789ab-2") is True
    # Accepted by kinds.kind_of("jr/heal-fix-1234") == "heal", but rejected by hex guard!
    assert kinds.kind_of("jr/heal-fix-1234") == "heal"
    assert sup.validate_heal_branch("jr/heal-fix-1234") is False
    assert sup.validate_heal_branch("jr/heal-zzzz1234") is False
    for bad in ("", "main", "jr/heal-", "jr/heal-../x", "jr/heal-a b", "jr/tick-20261129-0000", "feat/heal-abc"):
        assert sup.validate_heal_branch(bad) is False, f"expected False for {bad!r}"


# 13. Dry-run uses peek_claim (store untouched on disk), validates target read-only, starts no delegate
def test_dry_run_uses_peek_claim_without_mutating_store_or_launching_delegate(tmp_path, capsys):
    sup = _sup()
    _, clone = _make_repo_pair(tmp_path)
    env = _base_env(tmp_path, clone)
    store_path = Path(env["JR_HEAL_STATE"])
    rec = _record_ci_incident(store_path)
    before = store_path.read_bytes()
    spawned = []

    rc = sup.run(dry_run=True, env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp",
                 spawner=lambda *a, **kw: spawned.append(a))
    assert rc == 0
    assert spawned == []
    assert store_path.read_bytes() == before
    out = capsys.readouterr().out
    assert "dry-run: nothing claimed" in out
    decision = runner_gates.last_json_object(out)
    assert decision is not None
    assert decision["action"] == "would_claim"
    assert decision["incident_id"] == rec["id"]
    assert decision["mode"] == "heal"
    assert decision["target"] == rec["branch"]


# 14. Delegate launch failure (no pid) -> HEAL DEFER room post, exit 1
def test_delegate_launch_failure_without_pid_posts_heal_defer(tmp_path):
    sup = _sup()
    _, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    inc = {"id": "deadbeef1234", "branch": "jr/heal-deadbeef1234", "context": {"check": "jr-tests"}}
    inc_path = run_dir / "incident.json"
    inc_path.write_text(json.dumps(inc), encoding="utf-8")

    posted = []
    manifest = {
        "clone": str(clone), "delegate": str(tmp_path / "d.py"), "delegate_python": sys.executable,
        "review_python": sys.executable, "python": sys.executable, "slug": "o/r",
        "run_dir": str(run_dir), "id": inc["id"], "hbr": inc["branch"], "main": main_sha,
        "prn": "", "tgt": inc["branch"], "start": main_sha, "incident_path": str(inc_path),
    }
    rc = sup.supervise_run(
        manifest,
        delegate_launcher=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, '{"verdict": "BUSY"}', "busy"),
        room_poster=lambda msg, _e: posted.append(msg) or True,
        env={},
    )
    assert rc == 1
    assert len(posted) == 1 and "HEAL DEFER deadbeef1234: delegate did not launch" in posted[0]


# 15. Post-delegate uncommitted leftovers saved to $RUN/leftover.patch, clone reset to main, committed branch preserved
def test_post_delegate_uncommitted_leftovers_saved_and_branch_preserved(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")
    _git(clone, "checkout", "-q", "-b", "dasbrow/heal-work")
    (clone / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(clone, "add", "app.py")
    _git(clone, "commit", "-q", "-m", "good fix")
    tip = _git(clone, "rev-parse", "HEAD")
    # Uncommitted leftover mid-edit + untracked file
    (clone / "app.py").write_text("VALUE = 999\n", encoding="utf-8")
    (clone / "scratch.tmp").write_text("stray\n", encoding="utf-8")

    run_dir = tmp_path / "run"
    run_dir.mkdir()
    body = run_dir / "BODY.md"
    body.write_text("Fixed app value.\n", encoding="utf-8")
    inc = {"id": "deadbeef1234", "branch": "jr/heal-deadbeef1234", "context": {"check": "jr-tests"}}
    posted = []
    gh_calls = []

    def fake_gh(*args):
        gh_calls.append(args)
        if args[:2] == ("pr", "create"):
            return subprocess.CompletedProcess(args, 0, "https://github.com/o/r/pull/501\n", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    rc = sup.relay_result(
        clone=clone, run_dir=run_dir, incident=inc, main_sha=main_sha, prn="",
        tgt=inc["branch"], hbr=inc["branch"], start=main_sha, slug="o/r",
        verdict="PASS", dbr="dasbrow/heal-work", reason="ok",
        gh=fake_gh, room_poster=lambda msg, _e: posted.append(msg) or True, env={},
    )
    assert rc == 0
    leftover = run_dir / "leftover.patch"
    assert leftover.is_file()
    assert "VALUE = 999" in leftover.read_text(encoding="utf-8")
    assert _git(clone, "status", "--porcelain") == ""
    assert _git(clone, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert _git(origin, "rev-parse", "refs/heads/jr/heal-deadbeef1234") == tip


# 16. No-change (TIP == START or missing branch) -> HEAL NO-CHANGE room post, exit 0, nothing pushed
def test_no_change_or_missing_branch_posts_heal_no_change_and_pushes_nothing(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")
    _git(clone, "branch", "dasbrow/no-commit")
    inc = {"id": "deadbeef1234", "branch": "jr/heal-deadbeef1234", "context": {"check": "jr-tests"}}

    for dbr in ("", "dasbrow/missing", "dasbrow/no-commit"):
        run_dir = tmp_path / f"run-{dbr.replace('/', '_') or 'empty'}"
        run_dir.mkdir()
        (run_dir / "BODY.md").write_text("root cause not found\n", encoding="utf-8")
        posted = []
        rc = sup.relay_result(
            clone=clone, run_dir=run_dir, incident=inc, main_sha=main_sha, prn="",
            tgt=inc["branch"], hbr=inc["branch"], start=main_sha, slug="o/r",
            verdict="FAIL", dbr=dbr, reason="no_fix",
            room_poster=lambda msg, _e: posted.append(msg) or True, env={},
        )
        assert rc == 0
        assert len(posted) == 1 and "HEAL NO-CHANGE deadbeef1234" in posted[0]
    assert _git(origin, "ls-remote", "--heads", str(origin), "refs/heads/jr/heal-deadbeef1234") == ""


# 17. Non-fast-forward PR-fix TIP or heal TIP with != 1 merge-base -> HEAL DEFER, nothing pushed
def test_non_ff_pr_fix_tip_or_multiple_merge_bases_heal_tip_posts_heal_defer(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")

    # Case A: PR-fix where TIP is NOT a descendant of START
    _git(clone, "checkout", "-q", "-b", "feat/pr-branch")
    (clone / "a.py").write_text("a = 1\n", encoding="utf-8")
    _git(clone, "add", "a.py")
    _git(clone, "commit", "-q", "-m", "pr start")
    start_sha = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", "feat/pr-branch")

    _git(clone, "checkout", "-q", "-b", "dasbrow/rewrote", main_sha)
    (clone / "b.py").write_text("b = 1\n", encoding="utf-8")
    _git(clone, "add", "b.py")
    _git(clone, "commit", "-q", "-m", "unrelated")

    run_dir_a = tmp_path / "run_a"
    run_dir_a.mkdir()
    (run_dir_a / "BODY.md").write_text("summary\n", encoding="utf-8")
    posted_a = []
    inc_a = {"id": "aaaa11112222", "branch": "jr/heal-aaaa11112222", "context": {"check": "review-fix:#5"}}
    rc_a = sup.relay_result(
        clone=clone, run_dir=run_dir_a, incident=inc_a, main_sha=main_sha, prn="5",
        tgt="feat/pr-branch", hbr=inc_a["branch"], start=start_sha, slug="o/r",
        verdict="PASS", dbr="dasbrow/rewrote", reason="ok",
        room_poster=lambda msg, _e: posted_a.append(msg) or True, env={},
    )
    assert rc_a == 1
    assert "not a fast-forward" in posted_a[0]
    assert _git(origin, "rev-parse", "refs/heads/feat/pr-branch") == start_sha

    # Case B: Heal branch with an orphan commit (0 merge-bases with origin/main)
    _git(clone, "checkout", "-q", "--orphan", "dasbrow/orphan")
    (clone / "orphan.py").write_text("x = 1\n", encoding="utf-8")
    _git(clone, "add", "orphan.py")
    _git(clone, "commit", "-q", "-m", "orphan")
    _git(clone, "checkout", "-q", "main")

    run_dir_b = tmp_path / "run_b"
    run_dir_b.mkdir()
    (run_dir_b / "BODY.md").write_text("summary\n", encoding="utf-8")
    posted_b = []
    inc_b = {"id": "bbbb11112222", "branch": "jr/heal-bbbb11112222", "context": {"check": "jr-tests"}}
    rc_b = sup.relay_result(
        clone=clone, run_dir=run_dir_b, incident=inc_b, main_sha=main_sha, prn="",
        tgt=inc_b["branch"], hbr=inc_b["branch"], start=main_sha, slug="o/r",
        verdict="PASS", dbr="dasbrow/orphan", reason="ok",
        room_poster=lambda msg, _e: posted_b.append(msg) or True, env={},
    )
    assert rc_b == 1
    assert "0 merge-bases" in posted_b[0]


# 18. Empty BODY: conflict: PR-fix synthesizes fallback body and proceeds; non-conflict / heal aborts with HEAL DEFER
def test_empty_body_conflict_fallback_succeeds_while_non_conflict_defers(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")

    _git(clone, "checkout", "-q", "-b", "feat/c")
    (clone / "f.py").write_text("v = 1\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "pr commit")
    start_sha = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", "feat/c")

    _git(clone, "checkout", "-q", "-b", "dasbrow/work", start_sha)
    (clone / "f.py").write_text("v = 2\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "fix")
    tip_sha = _git(clone, "rev-parse", "HEAD")
    _git(clone, "checkout", "-q", "main")

    # Non-conflict PR-fix with missing BODY -> HEAL DEFER
    run_rf = tmp_path / "run_rf"
    run_rf.mkdir()
    posted_rf = []
    rc_rf = sup.relay_result(
        clone=clone, run_dir=run_rf,
        incident={"id": "cc1122334455", "branch": "jr/heal-cc1122334455", "context": {"check": "review-fix:#9"}},
        main_sha=main_sha, prn="9", tgt="feat/c", hbr="jr/heal-cc1122334455", start=start_sha, slug="o/r",
        verdict="PASS", dbr="dasbrow/work", reason="ok",
        room_poster=lambda msg, _e: posted_rf.append(msg) or True, env={},
    )
    assert rc_rf == 1 and "wrote no PR body" in posted_rf[0]
    assert _git(origin, "rev-parse", "refs/heads/feat/c") == start_sha

    # conflict: PR-fix with empty BODY -> synthesizes fallback body and pushes!
    run_cf = tmp_path / "run_cf"
    run_cf.mkdir()
    posted_cf = []
    gh_calls = []
    rc_cf = sup.relay_result(
        clone=clone, run_dir=run_cf,
        incident={"id": "cc1122334455", "branch": "jr/heal-cc1122334455", "context": {"check": "conflict:#9"}},
        main_sha=main_sha, prn="9", tgt="feat/c", hbr="jr/heal-cc1122334455", start=start_sha, slug="o/r",
        verdict="TIMEOUT", dbr="dasbrow/work", reason="timeout",
        gh=lambda *a: gh_calls.append(a) or subprocess.CompletedProcess(a, 0, "", ""),
        room_poster=lambda msg, _e: posted_cf.append(msg) or True, env={},
    )
    assert rc_cf == 0
    assert "Conflict with main resolved" in (run_cf / "BODY.md").read_text(encoding="utf-8")
    assert _git(origin, "rev-parse", "refs/heads/feat/c") == tip_sha
    assert "HEAL PUSH cc1122334455" in posted_cf[0]


# 19. ci_watch.relay_problems refusal (data/ edit, pytest.mark.skip, > 300 lines) -> HEAL REFUSED, nothing pushed
def test_relay_problems_refusal_posts_heal_refused_and_pushes_nothing(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")

    cases = [
        ("data_edit", "data/socs/x/chip.md", "id: x\n", "touches data/"),
        ("skip_test", "jr/test_skip.py", "import pytest\n@pytest.mark.skip\ndef test_a(): pass\n", "pytest.mark.skip"),
        ("too_big", "big.py", "\n".join(f"x{i} = {i}" for i in range(320)) + "\n", "more than 300"),
    ]
    for name, relpath, content, expected_msg in cases:
        dbr = f"dasbrow/{name}"
        _git(clone, "checkout", "-q", "-b", dbr, main_sha)
        target = clone / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        _git(clone, "add", relpath)
        _git(clone, "commit", "-q", "-m", name)
        _git(clone, "checkout", "-q", "main")

        run_dir = tmp_path / f"run_{name}"
        run_dir.mkdir()
        (run_dir / "BODY.md").write_text("fix\n", encoding="utf-8")
        posted = []
        hbr = f"jr/heal-dd000000000{cases.index((name, relpath, content, expected_msg))}"
        rc = sup.relay_result(
            clone=clone, run_dir=run_dir,
            incident={"id": hbr[len(kinds.HEAL_PREFIX):], "branch": hbr, "context": {"check": "jr-tests"}},
            main_sha=main_sha, prn="", tgt=hbr, hbr=hbr, start=main_sha, slug="o/r",
            verdict="PASS", dbr=dbr, reason="ok",
            room_poster=lambda msg, _e: posted.append(msg) or True, env={},
        )
        assert rc == 1
        assert "HEAL REFUSED" in posted[0] and expected_msg in posted[0]
        assert _git(origin, "ls-remote", "--heads", str(origin), f"refs/heads/{hbr}") == ""


# 20. conflict: PR-fix ancestor trimming on real git history
def test_conflict_pr_fix_ancestor_trimming_pushes_passing_merge_commit(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)

    # PR branch modifies app.py
    _git(clone, "checkout", "-q", "-b", "feat/trim")
    (clone / "app.py").write_text("VALUE = 10\n", encoding="utf-8")
    _git(clone, "add", "app.py")
    _git(clone, "commit", "-q", "-m", "pr change")
    pr_start = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", "feat/trim")

    # Main advances with conflicting change to app.py
    _git(clone, "checkout", "-q", "main")
    (clone / "app.py").write_text("VALUE = 20\n", encoding="utf-8")
    _git(clone, "add", "app.py")
    _git(clone, "commit", "-q", "-m", "main change")
    _git(clone, "push", "-q", "origin", "main")
    main_sha = _git(clone, "rev-parse", "HEAD")
    _git(clone, "fetch", "-q", "origin", "main")

    # Delegate starts at pr_start, merges origin/main (resolving conflict cleanly -> commit C),
    # then adds an extra unrequested >300-line refactor commit (TIP)!
    _git(clone, "checkout", "-q", "-b", "dasbrow/conflict-run", pr_start)
    p_merge = subprocess.run(["git", "-C", str(clone), "merge", "--no-commit", "origin/main"], capture_output=True)
    assert p_merge.returncode != 0  # genuine merge conflict
    (clone / "app.py").write_text("VALUE = 30\n", encoding="utf-8")
    _git(clone, "add", "app.py")
    _git(clone, "commit", "-q", "-m", "merge origin/main and resolve conflict")
    merge_commit = _git(clone, "rev-parse", "HEAD")

    (clone / "unrequested_refactor.py").write_text("\n".join(f"y{i} = {i}" for i in range(350)) + "\n", encoding="utf-8")
    _git(clone, "add", "unrequested_refactor.py")
    _git(clone, "commit", "-q", "-m", "split files nobody asked for")
    bad_tip = _git(clone, "rev-parse", "HEAD")
    assert bad_tip != merge_commit
    _git(clone, "checkout", "-q", "main")

    run_dir = tmp_path / "run_trim"
    run_dir.mkdir()
    (run_dir / "BODY.md").write_text("Resolved conflict.\n", encoding="utf-8")
    posted = []
    rc = sup.relay_result(
        clone=clone, run_dir=run_dir,
        incident={"id": "ee1122334455", "branch": "jr/heal-ee1122334455", "context": {"check": "conflict:#55"}},
        main_sha=main_sha, prn="55", tgt="feat/trim", hbr="jr/heal-ee1122334455", start=pr_start, slug="o/r",
        verdict="PASS", dbr="dasbrow/conflict-run", reason="ok",
        gh=lambda *a: subprocess.CompletedProcess(a, 0, "", ""),
        room_poster=lambda msg, _e: posted.append(msg) or True, env={},
    )
    assert rc == 0
    # Must push merge_commit (C), NOT bad_tip!
    assert _git(origin, "rev-parse", "refs/heads/feat/trim") == merge_commit
    body_after = (run_dir / "BODY.md").read_text(encoding="utf-8")
    assert "Relay note:" in body_after and merge_commit in body_after
    assert f"fast-forwarded {pr_start} -> {merge_commit}" in posted[0]


# 21. Remote branch non-ancestor (diverged remote) -> HEAL DEFER, no force push, remote ref unchanged
def test_diverged_remote_branch_refuses_force_push_and_defers(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")

    # Remote branch exists at an unrelated commit pushed by another clone
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(origin), str(other))
    _git(other, "checkout", "-q", "-b", "feat/div")
    (other / "remote.py").write_text("r = 1\n", encoding="utf-8")
    _git(other, "add", "remote.py")
    _git(other, "commit", "-q", "-m", "start")
    pr_start = _git(other, "rev-parse", "HEAD")
    _git(other, "push", "-q", "origin", "feat/div")
    _git(clone, "fetch", "-q", "origin", "refs/heads/feat/div")

    # Delegate commits on top of pr_start
    _git(clone, "checkout", "-q", "-b", "dasbrow/div", pr_start)
    (clone / "local.py").write_text("l = 1\n", encoding="utf-8")
    _git(clone, "add", "local.py")
    _git(clone, "commit", "-q", "-m", "delegate fix")
    _git(clone, "checkout", "-q", "main")

    # Meanwhile remote feat/div advances concurrently!
    (other / "remote.py").write_text("r = 2\n", encoding="utf-8")
    _git(other, "add", "remote.py")
    _git(other, "commit", "-q", "-m", "concurrent push")
    concurrent_tip = _git(other, "rev-parse", "HEAD")
    _git(other, "push", "-q", "origin", "feat/div")

    run_dir = tmp_path / "run_div"
    run_dir.mkdir()
    (run_dir / "BODY.md").write_text("fix\n", encoding="utf-8")
    posted = []
    rc = sup.relay_result(
        clone=clone, run_dir=run_dir,
        incident={"id": "ff1122334455", "branch": "jr/heal-ff1122334455", "context": {"check": "review-fix:#66"}},
        main_sha=main_sha, prn="66", tgt="feat/div", hbr="jr/heal-ff1122334455", start=pr_start, slug="o/r",
        verdict="PASS", dbr="dasbrow/div", reason="ok",
        room_poster=lambda msg, _e: posted.append(msg) or True, env={},
    )
    assert rc == 1
    assert "no force push" in posted[0]
    assert _git(origin, "rev-parse", "refs/heads/feat/div") == concurrent_tip


# 22. Full PR-fix relay on real bare origin: pushes TIP, ls-remote == TIP, edits PR description only when changed & <= 60000 bytes
def test_full_pr_fix_relay_pushes_edits_description_when_changed_and_under_60k_comments_and_posts(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")

    _git(clone, "checkout", "-q", "-b", "feat/prdesc")
    (clone / "f.py").write_text("x = 1\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "pr base")
    start1 = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", "feat/prdesc")

    # Subcase A: changed description <= 60000 bytes -> edits PR description, adds relay note, comments BODY, posts HEAL PUSH
    _git(clone, "checkout", "-q", "-b", "dasbrow/fix1", start1)
    (clone / "f.py").write_text("x = 2\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "fix 1")
    tip1 = _git(clone, "rev-parse", "HEAD")
    _git(clone, "checkout", "-q", "main")

    run1 = tmp_path / "run1"
    run1.mkdir()
    (run1 / "BODY.md").write_text("Fixed review finding.\n", encoding="utf-8")
    (run1 / "PR-DESCRIPTION.orig.md").write_text("Old description\n", encoding="utf-8")
    (run1 / "PR-DESCRIPTION.md").write_text("Corrected description\n", encoding="utf-8")
    gh1, posted1 = [], []
    rc1 = sup.relay_result(
        clone=clone, run_dir=run1,
        incident={"id": "112233445566", "branch": "jr/heal-112233445566", "context": {"check": "review-fix:#101"}},
        main_sha=main_sha, prn="101", tgt="feat/prdesc", hbr="jr/heal-112233445566", start=start1, slug="o/r",
        verdict="PASS", dbr="dasbrow/fix1", reason="ok",
        gh=lambda *a: gh1.append(a) or subprocess.CompletedProcess(a, 0, "", ""),
        room_poster=lambda msg, _e: posted1.append(msg) or True, env={},
    )
    assert rc1 == 0
    assert _git(origin, "rev-parse", "refs/heads/feat/prdesc") == tip1
    # the REST endpoint, never `gh pr edit`: the runner's gh 2.46 has pr edit read the PR's projectCards, which GitHub
    # refuses ("Projects (classic) is being deprecated"): 6 of 6 replacements failed 2026-12-04..15
    assert not any(c[:2] == ("pr", "edit") for c in gh1)
    edits = [c for c in gh1 if c[:4] == ("api", "-X", "PATCH", "repos/o/r/pulls/101")]
    assert len(edits) == 1 and edits[0][4] == "--input", gh1
    assert json.loads(Path(edits[0][5]).read_text(encoding="utf-8")) == {"body": "Corrected description\n"}
    assert any(c[:3] == ("pr", "comment", "101") and "--body-file" in c for c in gh1)
    assert "PR description was replaced" in (run1 / "BODY.md").read_text(encoding="utf-8")
    assert "HEAL PUSH 112233445566" in posted1[0]

    # Subcase B: description > 60000 bytes -> does NOT call gh pr edit
    _git(clone, "checkout", "-q", "-b", "dasbrow/fix2", tip1)
    (clone / "f.py").write_text("x = 3\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "fix 2")
    tip2 = _git(clone, "rev-parse", "HEAD")
    _git(clone, "checkout", "-q", "main")

    run2 = tmp_path / "run2"
    run2.mkdir()
    (run2 / "BODY.md").write_text("Second fix.\n", encoding="utf-8")
    (run2 / "PR-DESCRIPTION.orig.md").write_text("Old\n", encoding="utf-8")
    (run2 / "PR-DESCRIPTION.md").write_text("x" * 60001, encoding="utf-8")
    gh2, posted2 = [], []
    rc2 = sup.relay_result(
        clone=clone, run_dir=run2,
        incident={"id": "112233445566", "branch": "jr/heal-112233445566", "context": {"check": "review-fix:#101"}},
        main_sha=main_sha, prn="101", tgt="feat/prdesc", hbr="jr/heal-112233445566", start=tip1, slug="o/r",
        verdict="PASS", dbr="dasbrow/fix2", reason="ok",
        gh=lambda *a: gh2.append(a) or subprocess.CompletedProcess(a, 0, "", ""),
        room_poster=lambda msg, _e: posted2.append(msg) or True, env={},
    )
    assert rc2 == 0
    assert _git(origin, "rev-parse", "refs/heads/feat/prdesc") == tip2
    assert not any(c[:2] == ("pr", "edit") or c[:3] == ("api", "-X", "PATCH") for c in gh2)
    assert any(c[:3] == ("pr", "comment", "101") for c in gh2)


# 23. Full heal relay on real bare origin + never merges + isolated python3 -I --help
def test_full_heal_relay_pushes_creates_labelled_pr_never_merges_and_isolated_help(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")

    _git(clone, "checkout", "-q", "-b", "dasbrow/heal-ci", main_sha)
    (clone / "app.py").write_text("VALUE = 42\n", encoding="utf-8")
    _git(clone, "add", "app.py")
    _git(clone, "commit", "-q", "-m", "fix ci")
    tip = _git(clone, "rev-parse", "HEAD")
    _git(clone, "checkout", "-q", "main")

    run_dir = tmp_path / "run_heal"
    run_dir.mkdir()
    (run_dir / "BODY.md").write_text("## Root cause\nFixed.\n", encoding="utf-8")
    inc = {"id": "abcdef012345", "branch": "jr/heal-abcdef012345", "context": {"check": "jr-tests"}}
    gh_calls, posted = [], []

    def fake_gh(*args):
        gh_calls.append(args)
        if args[:2] == ("pr", "create"):
            return subprocess.CompletedProcess(args, 0, "https://github.com/o/r/pull/900\n", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    rc = sup.relay_result(
        clone=clone, run_dir=run_dir, incident=inc, main_sha=main_sha, prn="",
        tgt=inc["branch"], hbr=inc["branch"], start=main_sha, slug="o/r",
        verdict="PASS", dbr="dasbrow/heal-ci", reason="ok",
        gh=fake_gh, room_poster=lambda msg, _e: posted.append(msg) or True, env={},
    )
    assert rc == 0
    assert _git(origin, "rev-parse", "refs/heads/jr/heal-abcdef012345") == tip

    # Label create + PR create with HEAL_LABEL + REVIEW_LABEL, exact title, NEVER --auto / merge
    create_calls = [c for c in gh_calls if c[:2] == ("pr", "create")]
    assert len(create_calls) == 1
    cmd = create_calls[0]
    assert "--title" in cmd and cmd[cmd.index("--title") + 1] == "fix(ci): heal incident abcdef012345"
    assert "--head" in cmd and cmd[cmd.index("--head") + 1] == "jr/heal-abcdef012345"
    assert "--base" in cmd and cmd[cmd.index("--base") + 1] == "main"
    labels = [cmd[i + 1] for i, a in enumerate(cmd) if a == "--label"]
    assert labels == [kinds.HEAL_LABEL, kinds.REVIEW_LABEL]
    assert all("--auto" not in c and "merge" not in c for c in gh_calls)
    assert len(posted) == 1 and "HEAL PR abcdef012345" in posted[0] and "https://github.com/o/r/pull/900" in posted[0]

    # Isolated mode CLI --help
    p = subprocess.run([sys.executable, "-I", str(SUPERVISOR_SCRIPT), "--help"], capture_output=True, text=True)
    assert p.returncode == 0
    assert "supervise" in p.stdout


# Review BLOCK of #2222: a missing delegate aborts BEFORE any claim, in a live run and in a dry run
@pytest.mark.parametrize("dry", [False, True])
def test_a_missing_delegate_aborts_before_any_claim(tmp_path, capsys, monkeypatch, dry):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    env = _base_env(tmp_path, clone)
    env.pop("JR_DELEGATE", None)
    rec = _record_pr_fix_incident(Path(env["JR_HEAL_STATE"]), kind="conflict", pr=77, branch="feat/demo", head="0" * 40)
    before = Path(env["JR_HEAL_STATE"]).read_text(encoding="utf-8")
    spawned = []
    rc = sup.run(dry_run=dry, env=env, now=OUTSIDE_WINDOW, tmp_root=tmp_path / "tmp", spawner=lambda *a, **kw: spawned.append(a))
    assert rc == 1 and spawned == []
    assert "ABORT: JR_DELEGATE or JR_DELEGATE_PYTHON is not set" in capsys.readouterr().out
    assert Path(env["JR_HEAL_STATE"]).read_text(encoding="utf-8") == before        # nothing claimed


def test_a_refused_description_replacement_says_why(tmp_path):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")
    _git(clone, "checkout", "-q", "-b", "feat/why")
    (clone / "f.py").write_text("x = 1\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "pr base")
    start = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", "feat/why")
    _git(clone, "checkout", "-q", "-b", "dasbrow/why", start)
    (clone / "f.py").write_text("x = 2\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "fix")
    _git(clone, "checkout", "-q", "main")
    run = tmp_path / "run"
    run.mkdir()
    (run / "BODY.md").write_text("Fixed.\n", encoding="utf-8")
    (run / "PR-DESCRIPTION.orig.md").write_text("Old\n", encoding="utf-8")
    (run / "PR-DESCRIPTION.md").write_text("New\n", encoding="utf-8")
    out = io.StringIO()
    rc = sup.relay_result(
        clone=clone, run_dir=run,
        incident={"id": "aabbccddeeff", "branch": "jr/heal-aabbccddeeff", "context": {"check": "review-fix:#7"}},
        main_sha=main_sha, prn="7", tgt="feat/why", hbr="jr/heal-aabbccddeeff", start=start, slug="o/r",
        verdict="PASS", dbr="dasbrow/why", reason="ok",
        gh=lambda *a: subprocess.CompletedProcess(a, 1 if a[:1] == ("api",) else 0, "", "HTTP 403: denied\n"),
        room_poster=lambda msg, _e: True, env={}, out=out,
    )
    assert rc == 0
    assert "-- description of #7 could not be replaced: HTTP 403: denied" in out.getvalue(), out.getvalue()


def _desc_relay(tmp_path, tag, desc_bytes, gh, out, *, prepare=None):
    sup = _sup()
    origin, clone = _make_repo_pair(tmp_path)
    main_sha = _git(clone, "rev-parse", "HEAD")
    _git(clone, "checkout", "-q", "-b", f"feat/{tag}")
    (clone / "f.py").write_text("x = 1\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "pr base")
    start = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", f"feat/{tag}")
    _git(clone, "checkout", "-q", "-b", f"dasbrow/{tag}", start)
    (clone / "f.py").write_text("x = 2\n", encoding="utf-8")
    _git(clone, "add", "f.py")
    _git(clone, "commit", "-q", "-m", "fix")
    _git(clone, "checkout", "-q", "main")
    run = tmp_path / "run"
    run.mkdir()
    (run / "BODY.md").write_text("Fixed.\n", encoding="utf-8")
    (run / "PR-DESCRIPTION.orig.md").write_bytes(b"a\nb\n")
    (run / "PR-DESCRIPTION.md").write_bytes(desc_bytes)
    if prepare:
        prepare(run)
    posted = []
    rc = sup.relay_result(
        clone=clone, run_dir=run,
        incident={"id": "abcdefabcdef", "branch": "jr/heal-abcdefabcdef", "context": {"check": "review-fix:#9"}},
        main_sha=main_sha, prn="9", tgt=f"feat/{tag}", hbr="jr/heal-abcdefabcdef", start=start, slug="o/r",
        verdict="PASS", dbr=f"dasbrow/{tag}", reason="ok", gh=gh,
        room_poster=lambda msg, _e: posted.append(msg) or True, env={}, out=out,
    )
    return rc, posted


def test_the_description_is_sent_byte_for_byte_with_its_line_endings(tmp_path):
    calls = []
    rc, _ = _desc_relay(tmp_path, "crlf", b"a\r\nb\r\n",
                        lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 0, "", ""), io.StringIO())
    assert rc == 0
    edit = next(c for c in calls if c[:3] == ("api", "-X", "PATCH"))
    assert json.loads(Path(edit[5]).read_text(encoding="utf-8")) == {"body": "a\r\nb\r\n"}


def test_a_payload_that_cannot_be_written_still_comments_and_posts_the_push(tmp_path, monkeypatch):
    def no_space(*_a, **_kw):                          # the run dir is full: no payload file can be created
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(_sup().tempfile, "mkstemp", no_space)
    calls, out = [], io.StringIO()
    rc, posted = _desc_relay(tmp_path, "nofile", b"New\n",
                             lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 0, "", ""), out)
    assert rc == 0
    assert not any(c[:3] == ("api", "-X", "PATCH") for c in calls)
    assert "-- description of #9 could not be replaced: payload" in out.getvalue(), out.getvalue()
    assert any(c[:3] == ("pr", "comment", "9") for c in calls) and "HEAL PUSH abcdefabcdef" in posted[0]


def test_a_payload_path_symlinked_to_the_comment_never_overwrites_the_comment(tmp_path):
    calls = []
    rc, _ = _desc_relay(tmp_path, "alias", b"New\n",
                        lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 0, "", ""), io.StringIO(),
                        prepare=lambda run: (run / "PR-DESCRIPTION.json").symlink_to(run / "BODY.md"))
    assert rc == 0
    body = (tmp_path / "run" / "BODY.md").read_text(encoding="utf-8")
    assert body.startswith("Fixed.\n") and '"body"' not in body, body
    edit = next(c for c in calls if c[:3] == ("api", "-X", "PATCH"))
    payload = Path(edit[5])
    assert not payload.is_symlink() and payload.resolve() != (tmp_path / "run" / "BODY.md").resolve()
    assert json.loads(payload.read_text(encoding="utf-8")) == {"body": "New\n"}


def test_a_description_that_is_not_utf8_is_refused_never_sent_altered(tmp_path):
    calls, out = [], io.StringIO()
    rc, posted = _desc_relay(tmp_path, "latin1", b"caf\xe9\n",
                             lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 0, "", ""), out)
    assert rc == 0
    assert not any(c[:3] == ("api", "-X", "PATCH") for c in calls), calls
    assert "-- description of #9 could not be replaced: PR-DESCRIPTION.md is not UTF-8" in out.getvalue(), out.getvalue()
    assert "PR description was replaced" not in (tmp_path / "run" / "BODY.md").read_text(encoding="utf-8")
    assert any(c[:3] == ("pr", "comment", "9") for c in calls) and "HEAL PUSH abcdefabcdef" in posted[0]


def _unreadable(monkeypatch, name):
    real_open = Path.open

    def guarded(self, *a, **kw):
        if self.name == name:
            raise PermissionError(errno.EACCES, "Permission denied", str(self))
        return real_open(self, *a, **kw)

    monkeypatch.setattr(Path, "open", guarded)


@pytest.mark.parametrize("snapshot", [False, True], ids=["no-snapshot", "with-snapshot"])
def test_an_unreadable_description_is_refused_and_the_comment_and_push_still_follow(tmp_path, monkeypatch, snapshot):
    def prepare(run):
        if not snapshot:
            (run / "PR-DESCRIPTION.orig.md").unlink()
        _unreadable(monkeypatch, "PR-DESCRIPTION.md")

    calls, out = [], io.StringIO()
    rc, posted = _desc_relay(tmp_path, "unreadable", b"New\n",
                             lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 0, "", ""), out,
                             prepare=prepare)
    assert rc == 0
    assert not any(c[:3] == ("api", "-X", "PATCH") for c in calls), calls
    assert ("-- description of #9 could not be replaced: PR-DESCRIPTION.md: [Errno 13] Permission denied"
            in out.getvalue()), out.getvalue()
    assert any(c[:3] == ("pr", "comment", "9") for c in calls) and "HEAL PUSH abcdefabcdef" in posted[0]


def test_a_description_whose_type_cannot_be_read_is_refused_and_the_comment_and_push_still_follow(tmp_path, monkeypatch):
    real_is_file = Path.is_file

    def is_file(self, *a, **kw):
        # Python 3.11-3.13 `is_file` swallows only ENOENT/ENOTDIR/EBADF/ELOOP: a symlink into a dir the relay user
        # cannot traverse raises EACCES from it
        if self.name == "PR-DESCRIPTION.md":
            raise PermissionError(errno.EACCES, "Permission denied", str(self))
        return real_is_file(self, *a, **kw)

    calls, out = [], io.StringIO()
    rc, posted = _desc_relay(tmp_path, "notype", b"New\n",
                             lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 0, "", ""), out,
                             prepare=lambda run: monkeypatch.setattr(Path, "is_file", is_file))
    assert rc == 0
    assert not any(c[:3] == ("api", "-X", "PATCH") for c in calls), calls
    assert ("-- description of #9 could not be replaced: PR-DESCRIPTION.md: [Errno 13] Permission denied"
            in out.getvalue()), out.getvalue()
    assert any(c[:3] == ("pr", "comment", "9") for c in calls) and "HEAL PUSH abcdefabcdef" in posted[0]


def test_the_bytes_sent_are_the_bytes_the_size_and_change_checks_read(tmp_path, monkeypatch):
    real_open = Path.open
    first = {}

    def growing(self, mode="r", *a, **kw):
        # the first read of the corrected file sees its checked bytes; right after, it grows past the cap
        if self.name == "PR-DESCRIPTION.md" and "name" not in first:
            first["name"] = self.name
            data = real_open(self, "rb").read()
            self.write_bytes(b"x" * (_sup().MAX_PR_DESCRIPTION_BYTES + 1))
            return io.BytesIO(data) if "b" in mode else io.StringIO(data.decode("utf-8"))
        return real_open(self, mode, *a, **kw)

    sent = []

    def gh(*a):
        if a[:3] == ("api", "-X", "PATCH"):
            sent.append(json.loads(Path(a[5]).read_text(encoding="utf-8"))["body"])
        return subprocess.CompletedProcess(a, 0, "", "")

    rc, _ = _desc_relay(tmp_path, "grows", b"New\n", gh, io.StringIO(),
                        prepare=lambda run: monkeypatch.setattr(Path, "open", growing))
    assert rc == 0
    assert sent == ["New\n"], [len(x) for x in sent]
