"""The jr-review queue as a number (SPEC-jr-review-routing.md, "The review queue, visible").

2026-12-02 09:03Z the tenth open jr-review PR (#2355) filled the queue (`MAX_OPEN_REVIEW_PRS` = 10); from the 10:00
tick on, tick.py step 5b dropped every content stage, and nothing said so in the tick PR or the daily line for
about 60 hours. The count step 5b already computes is now printed in both places; nothing else changes."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import judge_store as js
import report
import review_routing
from test_tick import NOW, _stage, gh_with_prs, git_ok, run, wt_dir  # noqa: F401 — `wt_dir` is a fixture
from test_tick_review import _review_pr

CAP = review_routing.MAX_OPEN_REVIEW_PRS


def _pr(number, created):
    return {"number": number, "createdAt": created}


def _queue(n_before, last_number=2355, last_created="2026-12-02T09:03:03Z"):
    prs = [_pr(2100 + i, f"2026-11-2{i % 9}T0{i % 9}:03:00Z") for i in range(n_before)]
    return prs + [_pr(last_number, last_created)]


def test_under_the_cap_the_line_says_no_stage_is_dropped():
    assert review_routing.queue_line(_queue(3), CAP) == "review queue 4/10 · content stages dropped: no"


def test_at_the_cap_the_line_names_the_first_tick_that_ran_without_content_stages():
    assert review_routing.queue_line(_queue(9), CAP) == (
        "review queue 10/10 · content stages dropped: yes since the 2026-12-02 10:00 UTC tick (#2355 filled the queue)")


def test_over_the_cap_the_queue_was_filled_by_the_pr_that_reached_it_not_the_newest():
    prs = _queue(9) + [_pr(2400, "2026-12-03T15:20:00Z")]
    assert review_routing.queue_line(prs, CAP).startswith(
        "review queue 11/10 · content stages dropped: yes since the 2026-12-02 10:00 UTC tick (#2355")


def test_a_pr_opened_on_the_hour_fills_the_queue_for_that_same_tick_onward():
    line = review_routing.queue_line(_queue(9, 2356, "2026-12-02T11:00:00Z"), CAP)
    assert "since the 2026-12-02 11:00 UTC tick (#2356" in line


def test_review_prs_opened_in_the_same_second_never_crash_the_line():
    # 2026-12-05: sorting (createdAt, pr) tuples compared the PR dicts on a tie: "TypeError: '<' not supported between
    # instances of 'dict' and 'dict'", and a capped tick aborted while rendering its PR body. A tie keeps list order.
    same = "2026-12-02T09:03:03Z"
    prs = [_pr(2100 + i, f"2026-11-2{i}T08:00:00Z") for i in range(8)] + [_pr(2354, same), _pr(2355, same)]
    assert review_routing.queue_line(prs, CAP) == (
        "review queue 10/10 · content stages dropped: yes since the 2026-12-02 10:00 UTC tick (#2355 filled the queue)")


def test_a_capped_tick_whose_review_prs_share_a_creation_second_renders_its_pr_body(wt_dir):
    prs = [_review_pr(960 + i, 5) for i in range(3)]                     # one second for all three
    r = run(git=git_ok(wt_dir), gh=gh_with_prs(prs), stages=[_stage(["data/firmware/x"])], review_cap=3)
    assert r.review_capped and not r.aborted, r.aborted
    r.split = {"backfill": 1, "firmware": 2}                              # the hourly audit block carries the line
    assert "- review queue 3/3 · content stages dropped: yes since the " in report.render_pr_body(r)
    assert "(#962 filled the queue)" in report.render_pr_body(r)          # a tie keeps the listed order


def test_the_tick_pr_audit_block_carries_the_line_from_the_count_step_5b_used(wt_dir):
    prs = [_review_pr(930 + i, 5 - i) for i in range(3)]
    r = run(git=git_ok(wt_dir), gh=gh_with_prs(prs), stages=[_stage(["data/firmware/x"])], review_cap=3)
    assert r.review_capped and r.review_cap == 3
    r.split = {"backfill": 1, "firmware": 2}
    body = report.render_pr_body(r)
    first_tick = (NOW - timedelta(hours=3)).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    assert (f"- review queue 3/3 · content stages dropped: yes since the "
            f"{first_tick:%Y-%m-%d %H:00} UTC tick (#932 filled the queue)") in body
    assert body.index("- review queue") > body.index("### Autonomy audit")


def test_an_uncapped_tick_says_no(wt_dir):
    r = run(git=git_ok(wt_dir), gh=gh_with_prs([_review_pr(930, 5)]), stages=[], review_cap=3)
    r.split = {"backfill": 1, "firmware": 2}
    assert "- review queue 1/3 · content stages dropped: no" in report.render_pr_body(r)


def test_the_daily_judge_line_carries_the_same_two_values():
    listed = [{**_pr(2100 + i, f"2026-11-2{i}T01:00:00Z"), "labels": [{"name": "jr-review"}]} for i in range(9)]
    listed += [{**_pr(2355, "2026-12-02T09:03:03Z"), "labels": [{"name": "jr-review"}]},
               {**_pr(2360, "2026-12-02T12:00:00Z"), "labels": []}]                  # not in the review queue
    line = js.review_queue_line(lambda: listed)
    assert line == ("review queue 10/10 · content stages dropped: yes since the 2026-12-02 10:00 UTC tick "
                    "(#2355 filled the queue)")


def test_the_daily_judge_line_says_unreadable_when_github_cannot_be_read():
    assert js.review_queue_line(lambda: None) == "review queue: unreadable (GitHub PR list failed)"


def test_the_daily_text_prints_the_review_queue_line():
    from test_judge_store import TH, TODAY, fake_ex, fake_fetch
    snap = js.snapshot(fake_ex(), TODAY, "s", "p", fetch=fake_fetch, th=TH)
    result = js.evaluate(snap, None, [], TH, set())
    text = js.daily_text(snap, result, [], [], queue="review queue 4/10 · content stages dropped: no")
    assert "\nreview queue 4/10 · content stages dropped: no" in text


def test_tick_keeps_each_open_review_prs_creation_time():
    import tick
    out = tick._open_review_prs([{**_review_pr(930, 5)}], NOW)
    assert out[0]["createdAt"] == (NOW - timedelta(hours=5)).isoformat().replace("+00:00", "Z")
