"""The `lab` kind and its merge scope in scripts/data_merge.py (docs/handovers/2026-11-30-jr-hardware-lab, S2).

A jr/lab-<stamp> PR (label jr-data, author espatlas-jr) may only modify existing recipe.md files (the fields
scripts/check_lab.py allows) and files under docs/lab/; every recipe must PASS check_lab from main's code; an
INCONCLUSIVE check waits (a lab or network failure is never a verdict); `lab_automerge` + JR_LAB are its switches."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import data_merge as dm
import kinds

NOW = "2026-12-01T12:00:00Z"
ON = {"autonomy": {"lab_automerge": True}, "env": {"JR_LAB": ""}}
GREEN = {c: "pass" for c in dm.REQUIRED_CHECKS}


def pr(branch="jr/lab-20261201-1200", labels=("jr-data",), **kw):
    return {"number": 7, "headRefOid": "h" * 40, "headRefName": branch, "baseRefName": "main", "isCrossRepository": False,
            "author": {"login": "espatlas-jr"}, "labels": [{"name": l} for l in labels], "createdAt": NOW, **kw}


FILES = [{"path": "data/recipes/m5cardputer-adv__unigeek/recipe.md", "status": "modified"},
         {"path": "docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/20261201T000000Z.log", "status": "added"},
         {"path": "docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/result.json", "status": "added"},
         {"path": "docs/lab/queue.json", "status": "modified"}]


def st(files=FILES, lab=None, **kw):
    return {"checks": GREEN, "behind_by": 0, "files": files, "bookkeeping_ok": True, "facts_today": 0,
            "lab": lab if lab is not None else {"recipes": 1, "pass": 1, "inconclusive": 0, "problems": []},
            "lab_today": 0, **kw}


def test_the_lab_kind_is_registered_with_its_own_switch_and_kill():
    k = kinds.KINDS["lab"]
    assert k.matches("jr/lab-20261201-1200") and not k.matches("jr/lab-x")
    assert (k.owner_label, k.switch_flag, k.kill_variable, k.timeout_hours) == ("jr-data", "lab_automerge", "JR_LAB", 6)
    assert kinds.kind_of("jr/lab-20261201-1200") == "lab"


def test_main_ships_the_lab_switch_on_since_2026_12_11():
    """Off from 2026-11-30 until the first lab PRs were read; on after #2689 (a broken result never publishes a flash
    path) and the two broken items re-ran on the hardware with no rail (#2692, #2693, check-lab PASS)."""
    auto = json.loads((Path(dm.REPO) / "jr" / "autonomy.json").read_text())
    assert auto["lab_automerge"] is True


def test_a_clean_lab_pr_merges():
    assert dm.decide(pr(), st(), switches=ON, now=NOW)["action"] == "merge"


@pytest.mark.parametrize("switches", [{"autonomy": {"lab_automerge": False}, "env": {}},
                                      {"autonomy": {"lab_automerge": True}, "env": {"JR_LAB": "0"}}])
def test_either_switch_off_skips(switches):
    d = dm.decide(pr(), st(), switches=switches, now=NOW)
    assert d["action"] == "skip" and "switch off" in d["why"]


@pytest.mark.parametrize("extra", [{"path": "data/recipes/x__y/recipe.md", "status": "added"},
                                   {"path": "data/recipes/x__y/recipe.md", "status": "removed"},
                                   {"path": "data/firmware/x/firmware.md", "status": "modified"},
                                   {"path": "jr/lab/run.py", "status": "modified"},
                                   {"path": "docs/telemetry/yield.jsonl", "status": "modified"}])
def test_anything_outside_the_lab_scope_is_refused(extra):
    d = dm.decide(pr(), st(files=FILES + [extra]), switches=ON, now=NOW)
    assert d["action"] == "skip" and "scope" in d["why"], d


def test_a_failed_lab_check_is_refused():
    d = dm.decide(pr(), st(lab={"recipes": 1, "pass": 0, "inconclusive": 0, "problems": ["x: FAIL log"]}),
                  switches=ON, now=NOW)
    assert d["action"] == "skip" and "check_lab" in d["why"]


def test_an_inconclusive_lab_check_waits_and_never_times_out_as_a_veto():
    d = dm.decide(pr(), st(lab={"recipes": 1, "pass": 0, "inconclusive": 1, "problems": ["x: INCONCLUSIVE"]}),
                  switches=ON, now=NOW)
    assert d["action"] == "wait"


def test_zero_recipes_is_never_a_merge():
    d = dm.decide(pr(), st(files=FILES[1:], lab={"recipes": 0, "pass": 0, "inconclusive": 0, "problems": []}),
                  switches=ON, now=NOW)
    assert d["action"] == "skip"


def test_the_per_pr_and_per_day_caps_hold():
    many = [{"path": f"data/recipes/b__f{i}/recipe.md", "status": "modified"} for i in range(11)]
    d = dm.decide(pr(), st(files=many, lab={"recipes": 11, "pass": 11, "inconclusive": 0, "problems": []}),
                  switches=ON, now=NOW)
    assert d["action"] == "skip" and "per PR" in d["why"]
    d = dm.decide(pr(), st(lab_today=30), switches=ON, now=NOW)
    assert d["action"] == "skip" and "per day" in d["why"]


def test_a_lab_branch_without_the_data_label_or_from_someone_else_is_skipped():
    assert dm.decide(pr(labels=()), st(), switches=ON, now=NOW)["action"] == "skip"
    assert dm.decide(pr(author={"login": "someone"}), st(), switches=ON, now=NOW)["action"] == "skip"
