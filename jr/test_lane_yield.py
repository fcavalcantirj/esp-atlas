"""The ⑥→③ wire (docs/DARK-FACTORY.md §③/§⑥): the outcome loop's 14-day impressions per lane become a weekly row in
docs/telemetry/lane-yield.jsonl, and the allocator splits the hourly units between COMPLETE (backfill) and GROW (firmware)
in proportion to it, with a floor and a cap. Deterministic: the same two committed files give the same split."""
from __future__ import annotations

import json

import allocator
import lane_yield as ly


def cohort(lane, kind, week, pages, post14=None, effect14=None, mature=True):
    return {"lane": lane, "kind": kind, "week": week, "day": "2026-11-10", "pages": pages, "shas": ["abc"],
            "windows": {"14": {"pre": None if kind == "added" else 10, "post": post14 if mature else None,
                               "control_ratio": 1.0, "effect": effect14, "mature": mature, "control_pages": 50}}}


COHORTS = [
    cohort("tick", "added", "2026-W46", 45, post14=886),
    cohort("tick", "modified", "2026-W45", 103, post14=900, effect14=400.0),
    cohort("backfill", "modified", "2026-W48", 8, mature=False),            # 14-d window not yet mature: not counted
    cohort("person", "added", "2026-W44", 20, post14=100),
    cohort("demand", "added", "2026-W46", 2, post14=0),
]


def test_week_rows_map_lanes_and_count_only_mature_14d_windows():
    rows = {r["lane"]: r for r in ly.week_rows(COHORTS, week="2026-W49", source="outcomes-2026-12-04.json")}
    assert set(rows) == {"grow", "person", "demand"}                        # backfill/complete is immature: no row
    grow = rows["grow"]
    assert grow["pages"] == 148 and grow["impressions_14d"] == 886 + 400  # added: post; modified: the DiD effect
    assert grow["per_page"] == round((886 + 400) / 148, 2)
    assert grow["week"] == "2026-W49" and grow["source"] == "outcomes-2026-12-04.json"


def test_a_modified_cohort_without_an_effect_is_not_counted():
    rows = ly.week_rows([cohort("tick", "modified", "2026-W45", 10, post14=50, effect14=None)], week="2026-W49", source="x")
    assert rows == []


def test_cohorts_older_than_the_trailing_window_are_dropped():
    rows = ly.week_rows([cohort("tick", "added", "2026-W30", 10, post14=99)], week="2026-W49", source="x", trailing_weeks=8)
    assert rows == []


def test_appending_a_week_is_idempotent(tmp_path):
    path = tmp_path / "lane-yield.jsonl"
    rows = ly.week_rows(COHORTS, week="2026-W49", source="s")
    assert ly.append_week(path, rows) == len(rows)
    assert ly.append_week(path, rows) == 0
    assert len(path.read_text().splitlines()) == len(rows)
    assert ly.latest(ly.read_rows(path))["grow"]["week"] == "2026-W49"


def test_the_split_waits_until_both_complete_and_grow_are_measured():
    latest = {"grow": {"per_page": 8.7, "pages": 148}}
    assert ly.backfill_share(latest) is None                              # today: COMPLETE has no mature 14-d cohort


def test_the_split_is_proportional_with_a_floor_and_a_cap():
    both = lambda c, g: {"complete": {"per_page": c, "pages": 8}, "grow": {"per_page": g, "pages": 148}}
    assert ly.backfill_share(both(10.0, 10.0)) == 0.5
    assert ly.backfill_share(both(30.0, 10.0)) == ly.CAP_SHARE             # 0.75 capped: no lane runs alone
    assert ly.backfill_share(both(0.0, 10.0)) == ly.FLOOR_SHARE            # 0 clamped up: no lane starves
    assert ly.backfill_share(both(-5.0, 10.0)) == ly.FLOOR_SHARE           # a losing lane keeps the floor


def test_the_allocator_takes_the_yield_share_as_its_base_and_is_unchanged_without_it():
    base = allocator.allocate(30.0, 6)
    assert allocator.allocate(30.0, 6, yield_share=None) == base
    assert allocator.allocate(30.0, 6, yield_share=0.5) == {"backfill": 3, "firmware": 3}


def test_the_tick_report_prints_the_inputs():
    latest = {"complete": {"per_page": 2.0, "pages": 8, "week": "2026-W51"}, "grow": {"per_page": 8.0, "pages": 148, "week": "2026-W51"}}
    text = ly.report(latest, ly.backfill_share(latest))
    assert "complete 2.0/page (8 pages)" in text and "grow 8.0/page (148 pages)" in text and "backfill share 0.2" in text
    assert "gauge split" in ly.report({"grow": {"per_page": 8.0, "pages": 148, "week": "2026-W49"}}, None)


def test_pending_rows_come_from_the_newest_outcomes_file_once_a_week(tmp_path):
    from datetime import date as _date
    ledger, state = tmp_path / "lane-yield.jsonl", tmp_path / "state"
    state.mkdir()
    (state / "outcomes-2026-12-03.json").write_text(json.dumps([cohort("tick", "added", "2026-W46", 1, post14=1)]))
    (state / "outcomes-2026-12-04.json").write_text(json.dumps(COHORTS))
    rows = ly.pending_rows(ledger, state, _date(2026, 12, 4))
    assert {r["source"] for r in rows} == {"outcomes-2026-12-04.json"} and rows[0]["week"] == "2026-W49"
    ly.append_week(ledger, rows)
    assert ly.pending_rows(ledger, state, _date(2026, 12, 5)) == []          # same ISO week: nothing new
    assert ly.pending_rows(tmp_path / "x.jsonl", tmp_path / "empty", _date(2026, 12, 4)) == []   # no outcomes file yet
