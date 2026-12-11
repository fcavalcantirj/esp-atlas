"""jr/yield_ledger.py — rows per stage per tick, trailing-window lane yield, dead and stalled lanes."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import yield_ledger as yl

NOW = datetime(2026, 11, 17, 23, 2, tzinfo=timezone.utc)
SPLIT = {"backfill": 3, "firmware": 3}


def stages(backfill=0, admit=0, boardmap=0, topics=0):
    return [{"name": "backfill", "paths": [], "produced": backfill, "counts": {"filled": backfill, "skipped": 0, "cooled": 0, "cooling": 84}},
            {"name": "admit", "paths": [], "produced": admit, "counts": {}},
            {"name": "boardmap", "paths": ["data/firmware/x/recipes/y.md"] * boardmap, "produced": boardmap, "counts": {}},
            {"name": "admit_topics", "paths": [], "produced": topics, "counts": {}},
            {"name": "popularity_refresh", "paths": [], "produced": 0, "counts": {}}]


def test_rows_carry_units_produced_counts_and_the_tick_budget():
    rows = yl.rows_for_tick(stages(boardmap=2), SPLIT, NOW, calls=49, seconds=91.04, units_topics=2)
    assert [r["stage"] for r in rows] == ["backfill", "admit", "boardmap", "admit_topics"]   # the refresh stage is no lane
    by = {r["stage"]: r for r in rows}
    assert by["backfill"] == {"tick": "2026-11-17T23:00Z", "stage": "backfill", "units": 3, "produced": 0, "paths": 0,
                              "counts": {"filled": 0, "skipped": 0, "cooled": 0, "cooling": 84}, "calls": 49, "seconds": 91.0}
    assert (by["admit"]["units"], by["boardmap"]["units"], by["admit_topics"]["units"]) == (1, 2, 2)   # boardmap takes the odd unit
    assert by["boardmap"]["produced"] == 2 and by["boardmap"]["paths"] == 2


def test_append_is_idempotent_per_tick_and_stage_and_skips_corrupt_lines(tmp_path):
    p = tmp_path / "docs/telemetry/yield.jsonl"
    yl.append_rows(p, yl.rows_for_tick(stages(), SPLIT, NOW))
    yl.append_rows(p, yl.rows_for_tick(stages(boardmap=1), SPLIT, NOW))       # the same tick again: replaced, not doubled
    p.write_text(p.read_text() + "not json\n{\"tick\": 1}\n")
    rows = yl.read_rows(p)
    assert len(rows) == 4 and {r["stage"]: r["produced"] for r in rows}["boardmap"] == 1
    later = yl.append_rows(p, yl.rows_for_tick(stages(), SPLIT, NOW + timedelta(hours=1)))
    assert [r["tick"] for r in later] == ["2026-11-17T23:00Z"] * 4 + ["2026-11-18T00:00Z"] * 4
    assert all(json.loads(l) for l in p.read_text().splitlines())                  # the corrupt lines are gone after a rewrite


def ledger(hours, backfill=0, admit=0, boardmap=0, topics=0, split=SPLIT):
    rows = []
    for h in range(hours, 0, -1):
        rows += yl.rows_for_tick(stages(backfill, admit, boardmap, topics), split, NOW - timedelta(hours=h), units_topics=2)
    return rows


def test_lane_yield_counts_the_trailing_window_before_this_tick_only():
    rows = ledger(30, boardmap=1) + yl.rows_for_tick(stages(boardmap=9), SPLIT, NOW, units_topics=2)      # this tick's own row is never evidence
    y = yl.lane_yield(rows, NOW, 24)
    assert y["ticks_in_window"] == 24 and y["backfill"] == {"ticks": 24, "units": 72, "produced": 0}
    assert y["firmware"] == {"ticks": 24, "units": 72, "produced": 24} and y["topics"] == {"ticks": 24, "units": 48, "produced": 0}


def test_a_lane_without_units_in_a_tick_is_not_counted_for_that_tick():
    rows = ledger(24, boardmap=1, split={"backfill": 0, "firmware": 6})
    y = yl.lane_yield(rows, NOW, 24)
    assert y["backfill"] == {"ticks": 0, "units": 0, "produced": 0} and y["firmware"]["ticks"] == 24
    assert yl.dead_lanes(y, 24) == []            # parked is not dead


def test_dead_and_stalled_lanes_from_the_measured_shape():
    y = yl.lane_yield(ledger(24, boardmap=1), NOW, 24)
    assert yl.dead_lanes(y, 24) == ["backfill"] and yl.stalled_lanes(y, 24) == ["backfill", "topics"]
    silent = yl.lane_yield(ledger(51), NOW, 24)
    assert yl.dead_lanes(silent, 24) == [] and yl.stalled_lanes(silent, 24) == ["backfill", "firmware", "topics"]
    short = yl.lane_yield(ledger(23), NOW, 24)
    assert yl.dead_lanes(short, 24) == [] and yl.stalled_lanes(short, 24) == []
    assert yl.summary(y) == "yield backfill 0/72u firmware 24/72u topics 0/48u (24 ticks)"


# --- each lane judged over its own stall window (stall:topics 6dc6d10ac1fe-2, 2026-11-29) ----------------
# steering.json sets yield.topics_stall_ticks 48, but every lane was judged over stall_ticks 24: topics, which
# authors about one record a day (produced 11-27T10, 11-28T09, 11-29T10), opened a stall on a 24-tick gap.
YCFG = {"window_ticks": 24, "floor_units": 1, "stall_ticks": 24, "topics_stall_ticks": 48}


def test_topics_is_judged_over_topics_stall_ticks_and_the_others_over_stall_ticks():
    rows = ledger(50)
    next(r for r in rows if r["stage"] == "admit_topics" and r["tick"] == "2026-11-16T22:00Z")["produced"] = 1   # 25 ticks ago
    s = yl.stall(rows, NOW, YCFG)
    assert s["lanes"] == ["backfill", "firmware"] and s["stall_ticks"] == {"backfill": 24, "firmware": 24}
    assert s["yields"]["backfill"] == {"ticks": 24, "units": 72, "produced": 0} and s["yields"]["ticks_in_window"] == {"backfill": 24, "firmware": 24}
    assert yl.stall(ledger(47), NOW, YCFG)["lanes"] == ["backfill", "firmware"]          # topics' window not full yet
    silent = yl.stall(ledger(48), NOW, YCFG)
    assert silent["lanes"] == ["backfill", "firmware", "topics"] and silent["stall_ticks"]["topics"] == 48
    assert silent["yields"]["topics"] == {"ticks": 48, "units": 96, "produced": 0} and silent["yields"]["ticks_in_window"]["topics"] == 48
    assert yl.stall(ledger(30, boardmap=1, backfill=1, topics=1), NOW, YCFG) is None


# --- rows an open tick PR holds (stall:topics, 2026-11-19) ---------------------------------------------
# A tick that produced opens a jr-review PR and its yield row waits there with it; main's ledger only ever
# saw the silent ticks, so topics read 0/48u while #1828, #1875 and #1895 had authored 4 records.

import pending_prs  # noqa: E402
from publish import JR_LOGIN  # noqa: E402

READ = ("api", "-H", pending_prs.RAW_MEDIA)


def _text(rows):
    return "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)


def _pr(n, files=(yl.RELPATH,), **kw):
    return {"number": n, "headRefName": f"jr/tick-x-{n}", "headRefOid": f"oid{n}", "files": [{"path": f} for f in files],
            "author": {"login": JR_LOGIN}, "isCrossRepository": False, **kw}


def _gh(answers):
    calls = []

    def gh(*a):
        calls.append(a)
        for n, text in answers.items():
            if a == READ + (f"repos/o/r/contents/{yl.RELPATH}?ref=oid{n}",):
                return type("P", (), {"returncode": 0 if text is not None else 1, "stdout": text or ""})()
        return type("P", (), {"returncode": 1, "stdout": ""})()
    gh.calls = calls
    return gh


def test_rows_missing_keeps_what_main_has_and_adds_only_the_ticks_it_lacks():
    main = ledger(3)
    held = yl.rows_for_tick(stages(topics=1), SPLIT, NOW - timedelta(hours=5), units_topics=2)
    pr_copy = [dict(r, produced=7) for r in main] + held                        # main's own rows, as a stale PR copy
    assert yl.rows_missing(main, pr_copy) == held
    assert yl.rows_missing(main, held + held) == held                           # first copy wins, never doubled


def test_open_pr_rows_read_each_eligible_prs_ledger_at_its_pinned_head():
    held = yl.rows_for_tick(stages(topics=1), SPLIT, NOW - timedelta(hours=5), units_topics=2)
    prs = [_pr(1895), _pr(1894, files=("jr/proposed_ledger.json",)), {**_pr(6), "isCrossRepository": True},
           {**_pr(7), "author": {"login": "someone"}}]
    gh = _gh({1895: _text(held), 6: _text(ledger(1, topics=9)), 7: _text(ledger(1, topics=9))})
    rows, warnings = yl.open_pr_rows(gh, "o/r", prs)
    assert rows == held and warnings == []
    assert gh.calls == [READ + (f"repos/o/r/contents/{yl.RELPATH}?ref=oid1895",)]   # one read; foreign and fork PRs never


def test_an_unreadable_open_pr_ledger_is_a_warning_never_an_abort():
    rows, warnings = yl.open_pr_rows(_gh({1: None}), "o/r", [_pr(1), _pr(2, headRefOid=None)])
    assert rows == [] and len(warnings) == 2 and "#1" in warnings[0] and "#2" in warnings[1]


def test_a_gh_that_raises_is_a_warning_too():
    def gh(*a):
        raise RuntimeError("budget spent")
    rows, warnings = yl.open_pr_rows(gh, "o/r", [_pr(1)])
    assert rows == [] and warnings == ["open-PR yield rows from #1 unreadable: RuntimeError: budget spent"]


def test_merging_two_copies_keeps_every_row_once_and_mains_row_on_a_shared_key():
    main = (json.dumps({"tick": "2026-11-18T08:00Z", "stage": "admit", "produced": 0}) + "\n"
            + json.dumps({"tick": "2026-11-18T05:00Z", "stage": "admit", "produced": 0, "src": "main"}) + "\n")
    pr = (json.dumps({"tick": "2026-11-18T05:00Z", "stage": "admit", "produced": 0, "src": "pr"}) + "\n"
          + "not json\n" + json.dumps({"tick": "2026-11-18T06:00Z", "stage": "boardmap", "produced": 1}) + "\n")
    rows = [json.loads(line) for line in yl.merge_text(main, pr).splitlines()]
    assert [(r["tick"], r["stage"]) for r in rows] == [("2026-11-18T05:00Z", "admit"), ("2026-11-18T06:00Z", "boardmap"),
                                                       ("2026-11-18T08:00Z", "admit")]
    assert rows[0]["src"] == "main" and rows[1]["produced"] == 1
    assert yl.merge_text(yl.merge_text(main, pr), pr) == yl.merge_text(main, pr)


# --- the stall window ends with the tick that judges it (SPEC-jr-self-heal.md §1b, 2026-12-11) --------------
# Incident 214785f8dec6-4 was opened, and the heal delegate dispatched, by the 23:00Z tick whose own backfill
# filled a board: the stall was judged over the 24 ticks BEFORE it (what the allocator needs) and the watch,
# which runs after the stages, used it as is.

def test_a_lane_that_produced_in_this_tick_leaves_the_stall_and_counts_as_producing():
    rows = ledger(48)
    stall = yl.stall(rows, NOW, YCFG)
    yields = yl.lane_yield(rows, NOW, 24)
    assert stall["lanes"] == ["backfill", "firmware", "topics"]
    this_tick = yl.rows_for_tick(stages(backfill=1), SPLIT, NOW, units_topics=2)
    s, y, recovered = yl.after_tick(stall, yields, this_tick)
    assert recovered == ["backfill"]
    assert s["lanes"] == ["firmware", "topics"] and set(s["stall_ticks"]) == {"firmware", "topics"}
    assert "backfill" not in s["yields"] and set(s["yields"]["ticks_in_window"]) == {"firmware", "topics"}
    assert y["backfill"]["produced"] == 1 and y["firmware"]["produced"] == 0       # resolve_producing sees backfill now
    assert yields["backfill"]["produced"] == 0                                    # the allocator's view is not mutated


def test_every_stalled_lane_producing_in_this_tick_leaves_no_stall():
    rows = ledger(30)
    stall = yl.stall(rows, NOW, YCFG)
    assert stall["lanes"] == ["backfill", "firmware"]
    this_tick = yl.rows_for_tick(stages(backfill=1, boardmap=2), SPLIT, NOW, units_topics=2)
    s, y, recovered = yl.after_tick(stall, yl.lane_yield(rows, NOW, 24), this_tick)
    assert s is None and recovered == ["backfill", "firmware"] and y["firmware"]["produced"] == 2


def test_a_silent_tick_changes_nothing_and_no_stall_stays_none():
    rows = ledger(30)
    stall, yields = yl.stall(rows, NOW, YCFG), yl.lane_yield(rows, NOW, 24)
    silent = yl.rows_for_tick(stages(), SPLIT, NOW, units_topics=2)
    assert yl.after_tick(stall, yields, silent) == (stall, yields, [])
    assert yl.after_tick(None, yields, yl.rows_for_tick(stages(backfill=1), SPLIT, NOW, units_topics=2))[0] is None
    assert yl.after_tick(stall, None, []) == (stall, None, [])
