"""A deployed revision the run's clone does not hold yet is fetched once (SPEC-demand-work-consumer.md, 2026-12-31).

`contains_merge` asks `git merge-base --is-ancestor <merge> <revision>` in the runner's clone, fetched at the run's
start. A main commit merged and deployed mid-run is a revision git does not know: it answers neither yes (0) nor no
(1). Measured 2026-12-31: the 11:00 tick PR merged at 11:20:04Z, was live at 11:20:43Z, and the universe pass read that
deployment, so `universe-47d63a3eb068a9f5db9d85df` stayed pending although its merge is an ancestor. Then, for a full
40-hex revision only, one `git fetch -q --no-tags origin <revision>` and one more question; anything else stays false.

Run: cd jr && python3 -m pytest test_demand_closure_unknown_revision.py -v
"""
from __future__ import annotations

import os
import subprocess

import pytest

import demand_closure
from test_demand_closure import MERGE_SHA
from test_demand_closure_catalog_part import PR, Getter, candidate
from test_demand_closure import NEXT_NOW
from test_demand_closure_live_search import DEPLOYED
from test_demand_run import Proc

FETCH = ("fetch", "-q", "--no-tags", "origin", DEPLOYED)
ASK = ("merge-base", "--is-ancestor", MERGE_SHA, DEPLOYED)


class Clone:
    """A fake git: `answers` are merge-base's return codes in order; `fetch_rc` is the fetch's."""

    def __init__(self, *answers, fetch_rc=0):
        self.answers, self.fetch_rc, self.calls = list(answers), fetch_rc, []

    def __call__(self, *args):
        self.calls.append(args)
        if args[:2] == ("merge-base", "--is-ancestor"):
            return Proc(returncode=self.answers.pop(0))
        if args[:1] == ("fetch",):
            return Proc(returncode=self.fetch_rc)
        return Proc()


def test_a_revision_the_clone_does_not_hold_is_fetched_once_then_asked_again():
    git = Clone(128, 0)
    assert demand_closure.contains_merge(git, MERGE_SHA, DEPLOYED) is True
    assert git.calls == [ASK, FETCH, ASK]


@pytest.mark.parametrize("answer,expected", [(0, True), (1, False)])
def test_a_yes_or_a_no_never_fetches(answer, expected):
    git = Clone(answer)
    assert demand_closure.contains_merge(git, MERGE_SHA, DEPLOYED) is expected
    assert git.calls == [ASK]


def test_a_failed_fetch_stays_false_and_asks_no_second_time():
    git = Clone(128, fetch_rc=128)
    assert demand_closure.contains_merge(git, MERGE_SHA, DEPLOYED) is False
    assert git.calls == [ASK, FETCH]


@pytest.mark.parametrize("second", [1, 128])
def test_a_second_answer_other_than_yes_stays_false(second):
    git = Clone(128, second)
    assert demand_closure.contains_merge(git, MERGE_SHA, DEPLOYED) is False
    assert git.calls == [ASK, FETCH, ASK]


def test_a_short_revision_is_never_fetched():
    short = DEPLOYED[:7]
    git = Clone(128)
    assert demand_closure.contains_merge(git, MERGE_SHA, short) is False
    assert git.calls == [("merge-base", "--is-ancestor", MERGE_SHA, short)]


def test_a_catalog_part_receipt_read_at_a_deploy_newer_than_the_clone_contains_the_merge():
    git = Clone(128, 0)
    receipt, why = demand_closure.observe(candidate(), PR, {}, mined_revision=None, git=git, now=NEXT_NOW,
                                          fetch=Getter())
    assert why == "" and receipt["deployment"] == DEPLOYED and receipt["contains_merge"] is True
    assert FETCH in git.calls


# --- real git: a local origin, a clone fetched before the deploy's commit existed -------------------------------

def _run(*args, cwd):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env, timeout=60)


def _commit(work, message):
    assert _run("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty",
                "-m", message, cwd=work).returncode == 0
    assert _run("push", "-q", "origin", "HEAD:main", cwd=work).returncode == 0
    return _run("rev-parse", "HEAD", cwd=work).stdout.strip()


def test_real_git_fetches_a_deploy_merged_after_the_runs_fetch(tmp_path):
    origin, work, runner = tmp_path / "origin.git", tmp_path / "work", tmp_path / "runner"
    assert _run("init", "-q", "--bare", "-b", "main", str(origin), cwd=tmp_path).returncode == 0
    assert _run("clone", "-q", str(origin), str(work), cwd=tmp_path).returncode == 0
    merge = _commit(work, "the work's merge")
    assert _run("clone", "-q", "-b", "main", str(origin), str(runner), cwd=tmp_path).returncode == 0  # the run's fetch
    deployed = _commit(work, "a tick PR merged mid-run")

    def git(*args):
        return _run(*args, cwd=runner)

    assert git("merge-base", "--is-ancestor", merge, deployed).returncode not in (0, 1)   # unknown to the clone
    assert demand_closure.contains_merge(git, merge, deployed) is True
    assert git("rev-parse", "refs/remotes/origin/main").stdout.strip() == merge            # no ref moved
