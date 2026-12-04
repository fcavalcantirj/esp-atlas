"""Tests for jr/build_targets_runner.py — runner entry point replacing jr-build-targets.sh."""
from __future__ import annotations

import fcntl
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RUNNER_SCRIPT = REPO / "jr" / "build_targets_runner.py"


def _runner():
    import build_targets_runner
    return build_targets_runner


def _base_env(tmp_path: Path, temp_mc: str = "60000") -> dict[str, str]:
    tf = tmp_path / "temp"
    tf.write_text(f"{temp_mc}\n", encoding="utf-8")
    return {
        "JR_THERMAL_FILE": str(tf),
        "JR_LOCK": str(tmp_path / "tick.lock"),
        "JR_PYTHON": sys.executable,
        "JR_STATE_DIR": str(tmp_path / "state"),
        "JR_BUILD_TARGETS_LOG_DIR": str(tmp_path / "logs"),
    }


def test_thermal_skip_exits_zero_without_running_child(tmp_path, capsys):
    mod = _runner()
    env = _base_env(tmp_path, temp_mc="79000")
    ran = []
    rc = mod.run(env=env, child_runner=lambda *a, **kw: ran.append(a))
    assert rc == 0
    assert ran == []
    assert "skipped, SoC too hot" in capsys.readouterr().out


def test_held_tick_lock_skip_exits_zero_without_running_child(tmp_path, capsys):
    mod = _runner()
    env = _base_env(tmp_path)
    lock = Path(env["JR_LOCK"])
    ran = []
    with open(lock, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rc = mod.run(env=env, child_runner=lambda *a, **kw: ran.append(a))
        fcntl.flock(fh, fcntl.LOCK_UN)
    assert rc == 0
    assert ran == []
    assert "tick holds the lock, skipped" in capsys.readouterr().out


def test_dry_run_omits_publish_emits_decision_json_and_posts_nothing(tmp_path, capsys):
    mod = _runner()
    env = _base_env(tmp_path)
    seen_cmds = []
    posted = []

    def fake_child(cmd, *, timeout, grace, env):
        seen_cmds.append(cmd)
        payload = {
            "mode": "dry-run",
            "status": "noop",
            "reason": "dry-run",
            "repos_checked": 5,
            "facts_count": 2,
            "recipes": ["b1__fw1", "b2__fw2"],
            "pr_url": None,
            "label": "jr-data",
            "label_added": None,
        }
        return 0, json.dumps(payload) + "\n", "build-targets dry run: 2 new linked fact(s)\n"

    rc = mod.run(
        dry_run=True,
        env=env,
        child_runner=fake_child,
        room_poster=lambda msg, _env: posted.append(msg) or True,
    )
    assert rc == 0
    assert len(seen_cmds) == 1
    assert "--json" in seen_cmds[0] and "--publish" not in seen_cmds[0]
    assert posted == []
    decision = json.loads(capsys.readouterr().out)
    assert decision == {
        "action": "dry_run",
        "status": "noop",
        "repos_checked": 5,
        "facts_count": 2,
        "recipes": ["b1__fw1", "b2__fw2"],
    }


def test_publish_noop_posts_nothing_and_exits_zero(tmp_path):
    mod = _runner()
    env = _base_env(tmp_path)
    posted = []
    gh_calls = []

    def fake_child(cmd, *, timeout, grace, env):
        assert "--publish" in cmd and "--json" in cmd
        payload = {
            "mode": "publish",
            "status": "noop",
            "reason": "no new linked facts",
            "repos_checked": 5,
            "facts_count": 0,
            "recipes": [],
            "pr_url": None,
            "label": "jr-data",
            "label_added": None,
        }
        return 0, json.dumps(payload) + "\n", "build-targets publish: 0 new linked fact(s)\n"

    rc = mod.run(
        dry_run=False,
        env=env,
        child_runner=fake_child,
        gh=lambda *a: gh_calls.append(a) or subprocess.CompletedProcess(a, 0, "{}", ""),
        room_poster=lambda msg, _env: posted.append(msg) or True,
    )
    assert rc == 0
    assert posted == []
    assert gh_calls == []


def test_publish_verifies_data_label_via_json_and_posts_room(tmp_path):
    mod = _runner()
    env = {**_base_env(tmp_path), "JR_JOB_LABEL": "job-bt-test"}
    posted = []
    gh_calls = []
    pr_url = "https://github.com/o/r/pull/301"

    def fake_child(cmd, *, timeout, grace, env):
        payload = {
            "mode": "publish",
            "status": "published",
            "reason": "",
            "repos_checked": 5,
            "facts_count": 1,
            "recipes": ["b1__fw1"],
            "pr_url": pr_url,
            "label": "jr-data",
            "label_added": True,
        }
        return 0, json.dumps(payload) + "\n", f"  published: {pr_url}\n"

    def fake_gh(*args):
        gh_calls.append(args)
        return subprocess.CompletedProcess(args, 0, json.dumps({"labels": [{"name": "jr-data"}]}), "")

    rc = mod.run(
        dry_run=False,
        env=env,
        child_runner=fake_child,
        gh=fake_gh,
        room_poster=lambda msg, _env: posted.append(msg) or True,
    )
    assert rc == 0
    assert gh_calls == [("pr", "view", pr_url, "--json", "labels")]
    assert len(posted) == 1
    assert "BUILD-TARGETS PR" in posted[0]
    assert "job-bt-test" in posted[0]
    assert pr_url in posted[0]
    assert "jr-data" in posted[0]


def test_publish_missing_data_label_triggers_add_label_repair(tmp_path):
    mod = _runner()
    env = _base_env(tmp_path)
    posted = []
    gh_calls = []
    pr_url = "https://github.com/o/r/pull/302"
    view_count = {"n": 0}

    def fake_child(cmd, *, timeout, grace, env):
        payload = {
            "mode": "publish",
            "status": "published",
            "reason": "",
            "repos_checked": 5,
            "facts_count": 1,
            "recipes": ["b1__fw1"],
            "pr_url": pr_url,
            "label": "jr-data",
            "label_added": True,
        }
        return 0, json.dumps(payload) + "\n", ""

    def fake_gh(*args):
        gh_calls.append(args)
        if args[:2] == ("pr", "view"):
            view_count["n"] += 1
            labels = [] if view_count["n"] == 1 else [{"name": "jr-data"}]
            return subprocess.CompletedProcess(args, 0, json.dumps({"labels": labels}), "")
        if args[:2] == ("pr", "edit"):
            return subprocess.CompletedProcess(args, 1, "", "graphql failed")
        if args[:2] == ("api", "--method"):
            return subprocess.CompletedProcess(args, 0, "[]", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    rc = mod.run(
        dry_run=False,
        env=env,
        child_runner=fake_child,
        gh=fake_gh,
        room_poster=lambda msg, _env: posted.append(msg) or True,
    )
    assert rc == 0
    assert ("pr", "edit", pr_url, "--add-label", "jr-data") in gh_calls
    assert ("api", "--method", "POST", "repos/o/r/issues/302/labels", "-f", "labels[]=jr-data") in gh_calls
    assert view_count["n"] == 2
    assert len(posted) == 1 and "jr-data" in posted[0]


def test_child_nonzero_rc_posts_failure_and_returns_rc(tmp_path, capsys):
    mod = _runner()
    env = _base_env(tmp_path)
    posted = []

    def fake_child(cmd, *, timeout, grace, env):
        return 2, "", "boom line 1\nboom line 2\n"

    rc = mod.run(
        dry_run=False,
        env=env,
        child_runner=fake_child,
        room_poster=lambda msg, _env: posted.append(msg) or True,
    )
    assert rc == 2
    assert len(posted) == 1
    assert "BUILD-TARGETS RUN FAILED rc=2" in posted[0]
    assert "boom line 2" in posted[0]
    assert "jr-build-targets FAILED rc=2" in capsys.readouterr().out


def test_timeout_sigterm_then_sigkill_returns_124_and_posts_failure(tmp_path):
    mod = _runner()
    stub = tmp_path / "stub_hang.py"
    stub.write_text(
        "import signal, sys, time\n"
        "signal.signal(signal.SIGTERM, lambda *a: None)\n"
        "sys.stderr.write('hanging child\\n'); sys.stderr.flush()\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    env = {**_base_env(tmp_path), "JR_BUILD_TARGETS_TIMEOUT": "0.2"}
    posted = []

    rc = mod.run(
        dry_run=False,
        env=env,
        script_path=stub,
        kill_grace=0.2,
        room_poster=lambda msg, _env: posted.append(msg) or True,
    )
    assert rc == 124
    assert len(posted) == 1
    assert "BUILD-TARGETS RUN FAILED rc=124" in posted[0]


def test_corrupt_or_empty_child_stdout_fails_closed(tmp_path):
    mod = _runner()
    env = _base_env(tmp_path)
    posted = []

    for bad_out in ("", "not-json\n", "[]\n"):
        posted.clear()
        rc = mod.run(
            dry_run=False,
            env=env,
            child_runner=lambda cmd, *, timeout, grace, env, out=bad_out: (0, out, "some log\n"),
            room_poster=lambda msg, _env: posted.append(msg) or True,
        )
        assert rc == 1
        assert len(posted) == 1
        assert "BUILD-TARGETS RUN FAILED rc=1" in posted[0]


def test_build_targets_runner_isolated_mode_help():
    p = subprocess.run([sys.executable, "-I", str(RUNNER_SCRIPT), "--help"], capture_output=True, text=True)
    assert p.returncode == 0
    assert "--dry-run" in p.stdout
