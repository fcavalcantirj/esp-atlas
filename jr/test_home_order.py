"""jr/home_order.py — the home's 12 firmware cards (site-360 leftovers S2b, 2026-11-30).

Owner rule: 8 slots by search demand (GSC page impressions over the demand snapshot's 28-day window) and 4 by GitHub
stars (the runtime counts the site shows), each excluding what is already placed, interleaved search, search, stars
so both kinds sit above the fold on a phone. No usable GSC pull: all 12 by stars. Weekly, inside the tick."""
from __future__ import annotations

import json

import home_order as ho

ELIGIBLE = {f"fw{i:02d}" for i in range(20)} | {"famous", "searched"}
STARS = {**{f"fw{i:02d}": 100 + i for i in range(20)}, "famous": 9000, "searched": 5}
IMPS = {**{f"fw{i:02d}": 1000 - 10 * i for i in range(20)}, "famous": 3, "searched": 2000}


def test_eight_search_and_four_stars_interleaved():
    slots = ho.blend(IMPS, STARS, ELIGIBLE)
    assert [s["source"] for s in slots] == ["search", "search", "stars"] * 4
    assert [s["id"] for s in slots if s["source"] == "search"] == ["searched"] + [f"fw{i:02d}" for i in range(7)]
    assert slots[0] == {"id": "searched", "source": "search", "value": 2000}
    assert len({s["id"] for s in slots}) == 12


def test_the_top_starred_firmware_with_low_search_demand_still_gets_a_card():
    slots = ho.blend(IMPS, STARS, ELIGIBLE)
    assert {"id": "famous", "source": "stars", "value": 9000} in slots
    assert slots[2]["id"] == "famous"                       # the first stars slot: above the fold on a phone


def test_no_gsc_means_twelve_by_stars():
    slots = ho.blend(None, STARS, ELIGIBLE)
    assert [s["source"] for s in slots] == ["stars"] * 12 and slots[0]["id"] == "famous"


def test_only_firmware_with_a_recipe_and_ties_break_by_stars_then_id():
    imps = {"a": 50, "b": 50, "c": 50, "norecipe": 99999}
    slots = ho.blend(imps, {"a": 1, "b": 7, "c": 7}, {"a", "b", "c"})
    assert [s["id"] for s in slots] == ["b", "c", "a"] and all(s["source"] == "search" for s in slots)


def test_short_demand_hands_its_slots_to_stars():
    slots = ho.blend({"fw00": 10}, STARS, ELIGIBLE)
    assert slots[0] == {"id": "fw00", "source": "search", "value": 10}
    assert [s["source"] for s in slots[1:]] == ["stars"] * 11


def _snapshot(root, date, ok=True, pages=None):
    d = root / "docs" / "demand"
    d.mkdir(parents=True, exist_ok=True)
    pages = pages if pages is not None else [{"page": "/firmware/searched", "impressions": 2000},
                                             {"page": "/firmware/fw00", "impressions": 1000},
                                             {"page": "/parts/esp32-c6", "impressions": 5000}]
    (d / f"{date}.json").write_text(json.dumps({"date": date, "window": {"start": "2026-10-31", "end": "2026-11-27"},
                                               "gsc_pull_ok": ok, "pages": pages}))


def test_demand_reads_firmware_pages_from_the_latest_fresh_snapshot(tmp_path):
    _snapshot(tmp_path, "2026-11-20", pages=[{"page": "/firmware/old", "impressions": 1}])
    _snapshot(tmp_path, "2026-11-29")
    imps, meta = ho.read_demand(tmp_path, "2026-11-30")
    assert imps == {"searched": 2000, "fw00": 1000} and meta["snapshot"] == "2026-11-29"
    assert ho.read_demand(tmp_path, "2026-12-08") == (None, None)               # 9 days old: stale
    _snapshot(tmp_path, "2026-12-01", ok=False)
    assert ho.read_demand(tmp_path, "2026-12-01") == (None, None)               # a failed GSC pull is no demand


def test_written_weekly_with_its_inputs_named(tmp_path):
    _snapshot(tmp_path, "2026-11-29")
    stars = lambda root: (STARS, "runtime")                                     # noqa: E731
    eligible = lambda root: ELIGIBLE                                            # noqa: E731
    path = ho.maybe_write(tmp_path, "2026-11-30", stars=stars, eligible=eligible)
    assert path == "docs/telemetry/home-order.json"
    doc = json.loads((tmp_path / path).read_text())
    assert doc["generated"] == "2026-11-30" and doc["stars_from"] == "runtime"
    assert doc["demand"] == {"snapshot": "2026-11-29", "window": {"start": "2026-10-31", "end": "2026-11-27"}}
    assert len(doc["slots"]) == 12
    assert ho.maybe_write(tmp_path, "2026-12-06", stars=stars, eligible=eligible) is None       # 6 days: not due
    assert ho.maybe_write(tmp_path, "2026-12-07", stars=stars, eligible=eligible) == path       # 7 days: due


def test_runtime_stars_fall_back_to_the_records(tmp_path):
    fw = tmp_path / "data" / "firmware" / "bruce"
    fw.mkdir(parents=True)
    (fw / "firmware.md").write_text("---\nid: bruce\npopularity:\n  stars: 1234\n---\n")
    def down(url):
        raise OSError("offline")
    assert ho.read_stars(tmp_path, fetch=down) == ({"bruce": 1234}, "records")
    runtime = {"records": {"bruce": {"stars": 1500}}}
    assert ho.read_stars(tmp_path, fetch=lambda url: json.dumps(runtime).encode()) == ({"bruce": 1500}, "runtime")


def test_eligible_is_every_firmware_a_recipe_names(tmp_path):
    for name, fw in (("b1__bruce", "bruce"), ("b2__bruce", "bruce"), ("b1__nemo", "nemo")):
        d = tmp_path / "data" / "recipes" / name
        d.mkdir(parents=True)
        (d / "recipe.md").write_text(f"---\nid: {name}\nboard: b\nfirmware: {fw}\n---\n")
    assert ho.read_eligible(tmp_path) == {"bruce", "nemo"}
