"""jr/kinds.py — Jr's kind registry (Jr full-autonomy plan, slice 1). Pure: no network, no git."""
import json
from pathlib import Path

import pytest

import kinds
import pending_prs
import review_routing

REPO = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("branch, kind", [
    ("jr/tick-20261128-1500", "tick"),
    ("jr/tick-20261128-0800-bf", "bf"),
    ("jr/tick-20261126-1930-bt", "bt"),
    ("jr/research-resolver-0cc6631792bcf99e9934f54b", "resolver"),
    ("jr/research-resolver-0cc6631792bcf99e9934f54", "research"),      # 23 hex: not a resolver key
    ("jr/research-pam-0fb4ec9f138e2a6f989bcb03", "research"),
    ("jr/demand-20261127", "demand"),
    ("jr/heal-fix-1234", "heal"),
    ("jr/quarantine-20261122", "quarantine"),
])
def test_every_real_branch_shape_has_exactly_its_kind(branch, kind):
    assert kinds.kind_of(branch) == kind
    assert [k for k in kinds.KINDS.values() if k.matches(branch)] in ([kinds.KINDS[kind]], [kinds.KINDS[kind], kinds.KINDS["tick"]],
                                                                       [kinds.KINDS[kind], kinds.KINDS["research"]])


@pytest.mark.parametrize("branch", ["", "main", "jr/tick-", "jr/tick-2026112-1500", "jr/tick-20261128-1500-xx",
                                    "jr/tick-20261128-1500-bf-2", "feat/jr/tick-20261128-1500", "jr/tickle-1",
                                    "jr/research-", "jr/heal-", "jr/other-1", "JR/TICK-20261128-1500"])
def test_an_unknown_shape_is_no_kind(branch):
    assert kinds.kind_of(branch) is None


def test_the_nine_kinds_and_their_policies_are_todays():
    k = kinds.KINDS
    assert sorted(k) == ["bf", "bt", "demand", "heal", "lab", "quarantine", "research", "resolver", "tick"]
    assert (k["resolver"].switch_flag, k["resolver"].kill_variable, k["resolver"].owner_label) == \
        ("code_automerge", "JR_CODE_AUTOMERGE", None)         # resolver work is code (2026-12-04)
    assert (k["lab"].owner_label, k["lab"].switch_flag, k["lab"].kill_variable, k["lab"].timeout_hours) == \
        ("jr-data", "lab_automerge", "JR_LAB", 6)            # the hardware lab (2026-11-30)
    assert (k["bf"].owner_label, k["bf"].switch_flag, k["bf"].kill_variable, k["bf"].timeout_hours) == \
        ("jr-data", "backfill_automerge", "JR_TICK_AUTOMERGE", 6)
    assert (k["bt"].owner_label, k["bt"].switch_flag, k["bt"].kill_variable, k["bt"].timeout_hours) == \
        ("jr-data", "build_target_automerge", "JR_TICK_AUTOMERGE", 6)
    assert (k["tick"].switch_flag, k["tick"].timeout_hours) == ("tick_automerge", 72)
    assert k["research"].switch_flag == k["demand"].switch_flag == "demand_automerge"
    assert (k["heal"].switch_flag, k["heal"].timeout_hours) == ("code_automerge", 48)   # 2026-12-13: a heal PR times out
    assert (k["quarantine"].owner_label, k["quarantine"].switch_flag) == ("jr-quarantine", "build_target_automerge")
    assert all(x.veto == "person-only" for x in k.values())


def test_every_switch_flag_exists_in_the_reviewed_switch_file():
    flags = json.loads((REPO / "jr" / "autonomy.json").read_text())
    assert {k.switch_flag for k in kinds.KINDS.values()} <= set(flags)


@pytest.mark.parametrize("value, env, on", [
    (True, {}, True),
    (True, {"JR_TICK_AUTOMERGE": ""}, True),
    (True, {"JR_TICK_AUTOMERGE": "1"}, True),
    (True, {"JR_TICK_AUTOMERGE": "0"}, False),
    (True, {"JR_TICK_AUTOMERGE": " 0 "}, False),
    (False, {}, False),
    (None, {}, False),
    ("true", {}, False),        # a string is never a switch
    (1, {}, False),             # nor a number
])
def test_switch_on_is_exactly_true_and_not_killed(value, env, on):
    autonomy = {} if value is None else {"backfill_automerge": value}
    got, why = kinds.switch_on("bf", autonomy, env)
    assert got is on and why


def test_switch_on_refuses_an_unreadable_switch_file():
    for autonomy in (None, [], "backfill_automerge"):
        assert kinds.switch_on("bf", autonomy, {})[0] is False


def test_the_timeout_label_and_marker_are_the_ones_pending_prs_honours():
    assert (kinds.TIMEOUT_LABEL, kinds.TIMEOUT_MARKER) == (pending_prs.TIMEOUT_LABEL, pending_prs.TIMEOUT_MARKER)
    assert kinds.REVIEW_LABEL == review_routing.REVIEW_LABEL


def test_the_registry_is_human_only():
    import code_canary
    assert "jr/kinds.py" in code_canary.HUMAN_ONLY


def test_heal_label_matches_chores_required_labels():
    import chores
    assert kinds.HEAL_LABEL == "jr-heal"
    assert kinds.HEAL_LABEL in chores.REQUIRED_LABELS
