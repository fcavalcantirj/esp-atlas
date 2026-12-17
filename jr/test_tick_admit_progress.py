"""The tick hands admit's backlog to the stall alarm (jr/admit_progress.py) and sends its nudges to
Telegram on a real run only; the alarm never aborts the tick."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import tick
from test_tick import git_ok, gh_ok, run, wt_dir  # noqa: F401


def admit_stage(backlog, decided=None):
    counts = {} if decided is None else {"newly_decided": decided}
    return lambda ctx: tick.StageResult("admit", summary="backlog 7 undecided; stopped before x/y", backlog=backlog,
                                        counts=counts)


def test_the_tick_hands_the_backlog_to_the_watcher(tmp_path):
    seen = []
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), stages=[admit_stage(7)],
            admit_watcher=lambda n, where, now, dry, decided=None: seen.append((n, dry)) or {"status": "ok", "nudges": []})
    assert seen == [(7, True)] and not r.aborted


def test_the_tick_hands_the_stages_new_decisions_to_the_watcher(tmp_path):
    seen = []
    run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), stages=[admit_stage(38, decided=40)],
        admit_watcher=lambda n, where, now, dry, decided=None: seen.append((n, decided)) or {"status": "ok", "nudges": []})
    assert seen == [(38, 40)]


@pytest.mark.parametrize("decided", [None, 0, 40])
def test_a_four_argument_watcher_still_observes_every_tick(tmp_path, decided):
    """Reviews of #2896: a watcher written before `decided` existed observes the tick whether the stage reported no
    count, a zero, or decisions; `decided` reaches only a watcher that accepts it."""
    seen = []
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), stages=[admit_stage(7, decided)],
            admit_watcher=lambda n, where, now, dry: seen.append(n) or {"status": "ok", "nudges": ["stalled!"]})
    assert seen == [7] and r.admit_progress["nudges"] == ["stalled!"]
    assert not any("admit progress" in w for w in r.warnings)


@pytest.mark.parametrize("decided", [0, 40])
def test_a_watcher_whose_second_parameter_is_named_decided_still_observes(tmp_path, decided):
    """Review of e6dff1ef: the name alone says nothing; the four positional slots already bind `decided` here."""
    seen = []
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), stages=[admit_stage(7, decided)],
            admit_watcher=lambda backlog, decided, now, dry: seen.append((backlog, decided)) or {"nudges": ["x"]})
    assert seen == [(7, "backlog 7 undecided; stopped before x/y")] and r.admit_progress["nudges"] == ["x"]
    assert not any("admit progress" in w for w in r.warnings)


@pytest.mark.parametrize("decided", [0, 40])
def test_a_watcher_that_takes_decided_receives_the_reported_count(tmp_path, decided):
    seen = []
    run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), stages=[admit_stage(7, decided)],
        admit_watcher=lambda n, where, now, dry, *, decided=None: seen.append((n, decided)) or {})
    assert seen == [(7, decided)]


def test_a_real_tick_sends_the_stall_nudge(wt_dir):
    sent = []
    run(git=git_ok(wt_dir), gh=gh_ok(), stages=[admit_stage(7)], notifier=sent.append,
        admit_watcher=lambda *a: {"status": "ok", "nudges": ["stalled!"]})
    assert "stalled!" in sent


def test_a_dry_run_sends_no_stall_nudge(tmp_path):
    sent = []
    run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), stages=[admit_stage(7)], notifier=sent.append,
        admit_watcher=lambda *a: {"status": "ok", "nudges": ["stalled!"]})
    assert sent == []


def test_a_failing_watcher_never_aborts_the_tick(tmp_path):
    def boom(*a):
        raise RuntimeError("disk full")
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), stages=[admit_stage(7)], admit_watcher=boom)
    assert not r.aborted and any("admit progress" in w for w in r.warnings)


def test_no_admit_stage_means_no_observation(tmp_path):
    seen = []
    run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), stages=[],
        admit_watcher=lambda *a: seen.append(a) or {"status": "ok", "nudges": []})
    assert seen == []


def test_the_hourly_entry_point_wires_the_real_admit_watcher(monkeypatch):
    got = {}
    monkeypatch.setattr(tick, "run_tick", lambda **kw: got.update(kw) or SimpleNamespace(aborted=None))
    tick.main(["--dry-run", "--no-telegram"])
    assert got.get("admit_watcher") is tick.default_admit_watcher
