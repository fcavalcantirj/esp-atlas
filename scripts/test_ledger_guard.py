"""Tests for scripts/ledger_guard.py — pure checks over two ledgers."""
from __future__ import annotations

import sys

import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_guard as lg  # noqa: E402


def _rec(k, status, **kw):
    return {"id": k, "repo": f"o/{k}", "status": status, **kw}


def test_appending_dated_rejections_and_reconciling_a_proposal_to_merged_is_fine():
    base = {"by_id": {"a": _rec("a", "proposed"), "m": _rec("m", "merged")}}
    head = {"by_id": {"a": _rec("a", "merged"), "m": _rec("m", "merged"),
                      "x": _rec("x", "rejected", expires="2026-10-07"), "y": _rec("y", "seen", expires="2026-10-07")}}
    assert lg.check(base, head) == []


def test_tick_153_shape_is_refused_merged_and_proposed_downgraded_by_ttl_rejections():
    base = {"by_id": {"esp-claw": _rec("esp-claw", "merged"), "taskhub": _rec("taskhub", "proposed")}}
    head = {"by_id": {"esp-claw": _rec("esp-claw", "rejected", expires="2026-10-07"),
                      "taskhub": _rec("taskhub", "rejected", expires="2026-10-07")}}
    out = lg.check(base, head)
    assert any(m.startswith("'esp-claw': merged -> rejected") for m in out)
    assert any(m.startswith("'taskhub': proposed -> rejected") for m in out)


def test_a_permanent_rejection_the_human_veto_may_follow_merged_or_proposed():
    base = {"by_id": {"m": _rec("m", "merged"), "p": _rec("p", "proposed")}}
    head = {"by_id": {"m": _rec("m", "rejected", reason="removed by a human"), "p": _rec("p", "rejected", reason="PR closed")}}
    assert lg.check(base, head) == []


def test_removed_records_and_undated_notes_and_key_mismatches_are_refused_but_a_corrupt_key_is_not():
    base = {"by_id": {"a": _rec("a", "merged")}}
    head = {"by_id": {"b": _rec("b", "seen"), "c": {"id": "zzz", "status": "rejected", "expires": "2026-10-07"}, "": _rec("", "rejected")}}
    out = lg.check(base, head)
    assert any("record removed: 'a'" in m for m in out)
    assert any("'b': seen without expires" in m for m in out)
    assert any("'c': id field 'zzz'" in m for m in out)
    assert not any("bad key" in m for m in out)   # a falsy key is corruption, not history — never audited


def test_removing_a_corrupt_empty_key_record_is_not_a_violation():
    base = {"by_id": {"a": _rec("a", "merged"), "": _rec("", "rejected", expires="2026-10-07")}}
    head = {"by_id": {"a": _rec("a", "merged")}}
    assert lg.check(base, head) == []


def test_removing_a_valid_record_still_fails():
    base = {"by_id": {"a": _rec("a", "merged")}}
    head = {"by_id": {}}
    out = lg.check(base, head)
    assert any("record removed: 'a'" in m for m in out)


def test_a_valid_record_with_id_not_matching_key_still_fails():
    base = {"by_id": {}}
    head = {"by_id": {"c": {"id": "zzz", "status": "rejected", "expires": "2026-10-07"}}}
    out = lg.check(base, head)
    assert any("'c': id field 'zzz'" in m for m in out)


def test_main_against_the_real_repo_is_green_for_an_unchanged_ledger():
    assert lg.main(["--base", "HEAD"]) == 0


# --- a machine close is a bounded hold, not a permanent veto (Jr full-autonomy slice 2 PR A, 2026-11-29) ----------
# A `proposed` record may become a TTL'd rejection only when jr/memory.py settled it as a timeout: reason
# "PR timed out…", its pr_ref kept, and expires at most 7 days after the PR's close (closed_at). Anything else
# keeps the old rule: only merged or a permanent rejection may follow a proposal.

def _timed_out(days, reason="PR timed out (expired): #1985", **kw):
    return _rec("s", "rejected", reason=reason, pr_ref="#1985", closed_at="2026-11-25T06:02:40+00:00",
                expires=f"2026-11-{25 + days:02d}T06:02:40+00:00" if days < 6 else "2026-12-02T06:02:40+00:00", **kw)


def test_a_timed_out_proposal_may_become_a_hold_of_at_most_seven_days():
    base = {"by_id": {"s": _rec("s", "proposed", pr_ref="#1985")}}
    assert lg.check(base, {"by_id": {"s": _timed_out(7)}}) == []
    lapsed = _rec("s", "rejected", reason="PR timed out: #2166", pr_ref="#1985", closed_at="2026-11-25T06:02:40+00:00",
                  expires="2026-11-25T06:02:40+00:00")
    assert lg.check(base, {"by_id": {"s": lapsed}}) == []


def test_a_timed_out_reason_with_a_thirty_day_ttl_is_refused():
    base = {"by_id": {"s": _rec("s", "proposed", pr_ref="#1985")}}
    long = _rec("s", "rejected", reason="PR timed out (expired): #1985", pr_ref="#1985",
                closed_at="2026-11-25T06:02:40+00:00", expires="2026-12-25T06:02:40+00:00")
    assert any("proposed -> rejected" in m for m in lg.check(base, {"by_id": {"s": long}}))


@pytest.mark.parametrize("head", [
    _rec("s", "rejected", reason="removed", expires="2026-11-26T00:00:00+00:00"),                     # untagged
    _rec("s", "rejected", reason="PR timed out: #1985", expires="2026-11-26T00:00:00+00:00",
         closed_at="2026-11-25T06:02:40+00:00"),                                                    # pr_ref dropped
    _rec("s", "rejected", reason="PR timed out: #1985", pr_ref="#1985", expires="2026-11-26T00:00:00+00:00"),  # no close
    _rec("s", "rejected", reason="PR timed out: #1985", pr_ref="#1985", closed_at="not a date",
         expires="2026-11-26T00:00:00+00:00"),
])
def test_every_other_ttld_rejection_of_a_proposal_is_still_refused(head):
    base = {"by_id": {"s": _rec("s", "proposed", pr_ref="#1985")}}
    assert any("proposed -> rejected" in m for m in lg.check(base, {"by_id": {"s": head}}))


def test_a_merged_record_still_changes_only_to_a_permanent_rejection():
    base = {"by_id": {"s": _rec("s", "merged", pr_ref="#1985")}}
    assert any("merged -> rejected" in m for m in lg.check(base, {"by_id": {"s": _timed_out(7)}}))
