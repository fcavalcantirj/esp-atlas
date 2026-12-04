"""The tick writes the hardware lab's queue (jr/lab/feeder.py) as bookkeeping riding its own commit, and a feeder
failure only warns (2026-11-30). Same harness as test_tick_dry_run."""
from __future__ import annotations

import shutil

import publish
import tick
from budget import Budget
from test_tick import GAUGE, GUARD_OK, NO_DEMAND, NO_SNAPSHOT, NOW, gh_ok, git_ok
from test_tick_dry_run import GROUNDABLE_MD, _checkout, offline  # noqa: F401


def _run(git, tmp_path, lab_queue):
    return tick.run_tick(dry_run=False, git=git, gh=gh_ok(), now=NOW, env={}, stages=None, gauge=GAUGE, guard=GUARD_OK,
                         notifier=None, snapshot=NO_SNAPSHOT, demand=NO_DEMAND, budget=Budget(clock=lambda: 0.0),
                         lock_path=tmp_path / "lock", lab_queue=lab_queue)


def _setup(tmp_path, monkeypatch):
    checkout = _checkout(tmp_path / "checkout")
    monkeypatch.setattr(tick, "REPO", checkout)
    wt = tmp_path / "wt"
    shutil.copytree(checkout, wt)
    monkeypatch.setattr(publish.tempfile, "mkdtemp", lambda prefix="": str(wt))
    return wt


def test_a_changed_queue_rides_the_ticks_commit(tmp_path, monkeypatch, offline):  # noqa: F811
    wt = _setup(tmp_path, monkeypatch)
    seen = []

    def lab_queue(root, now, dry_run):
        seen.append((root, now, dry_run))
        (root / "docs" / "lab").mkdir(parents=True, exist_ok=True)
        (root / "docs" / "lab" / "queue.json").write_text("{}\n")
        return True
    r = _run(git_ok(wt, diff=f"M\0{GROUNDABLE_MD}\0"), tmp_path, lab_queue)
    assert not r.aborted, r.aborted
    assert seen and seen[0][0] == wt and "docs/lab/queue.json" in r.extra_paths


def test_a_feeder_failure_warns_and_the_tick_goes_on(tmp_path, monkeypatch, offline):  # noqa: F811
    wt = _setup(tmp_path, monkeypatch)

    def boom(root, now, dry_run):
        raise RuntimeError("github down")
    r = _run(git_ok(wt, diff=f"M\0{GROUNDABLE_MD}\0"), tmp_path, boom)
    assert not r.aborted and any("lab queue failed" in w for w in r.warnings)
    assert "docs/lab/queue.json" not in r.extra_paths
