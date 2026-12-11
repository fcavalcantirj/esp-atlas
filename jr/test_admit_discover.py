"""The admit lane's third candidate source: repositories found by searching a zero-firmware board's name
(SPEC-espatlas-jr.md §3b, "The zero-firmware board source"). One search call per tick, for one board, rotating
by UTC hour through the boards that have no recipe, ordered by their search impressions. Same lane, same gates;
the only change in admission: a candidate from this source puts its first recipe on its board when the build
evidence names that board, else on today's choice."""
from __future__ import annotations

import json
import urllib.parse
from datetime import timedelta

import pytest

import admit_sources
import board_alias
import device_evidence
import stage_admit
import tools
from budget import Budget
from test_stage_admit import REPO, NOW, _counting_ctx, _entry, _meta, _pio_tree, _readme, root  # noqa: F401 — `root` is a fixture

pytestmark = pytest.mark.usefixtures("esp_sketch_raw")

TWO_BOARDS_INI = ("[env:devkit]\nplatform = espressif32\nframework = arduino\nboard = esp32-s3-devkitc-1\n\n"
                  "[env:lolin]\nplatform = espressif32\nframework = arduino\nboard = lolin_s3\n")
DEVKIT_ONLY_INI = "[env:devkit]\nplatform = espressif32\nframework = arduino\nboard = esp32-s3-devkitc-1\n"


def _demand(root, rows):
    """A demand snapshot in the test root: rows of (board id, impressions)."""
    d = root / "docs" / "demand"
    d.mkdir(parents=True, exist_ok=True)
    doc = {"date": NOW.strftime("%Y-%m-%d"), "items": [], "pages": [{"page": f"/parts/{b}", "impressions": n} for b, n in rows]}
    (d / f"{NOW.strftime('%Y-%m-%d')}.json").write_text(json.dumps(doc))


def _raw(ini):
    return lambda url: ini if url.endswith("/platformio.ini") else None


def _search_path(name):
    q = urllib.parse.quote(f'"{name}" in:name,description,readme')
    return f"search/repositories?q={q}&sort=stars&order=desc&per_page=30"


def _hits(*fulls):
    return {"total_count": len(fulls), "incomplete_results": False,
            "items": [{"full_name": f, "id": 900 + i, "fork": False, "archived": False} for i, f in enumerate(fulls)]}


@pytest.fixture
def live_discover(monkeypatch):
    """This module tests the source itself: undo conftest's stub. The board this tick searches is pinned to
    lolin-s3 (the order and the rotation have their own tests above)."""
    monkeypatch.setattr(admit_sources, "fetch_discover", admit_sources._fetch_discover_impl)
    monkeypatch.setattr(admit_sources, "discover_boards", lambda root, now: [("lolin-s3", "LOLIN S3")])


def test_the_source_and_its_cap_are_committed():
    src = admit_sources.load()["discover_board"]
    assert src["search_calls_per_tick"] == 1 and src["per_page"] == 30
    assert src["qualifiers"] == "in:name,description,readme"


def test_the_boards_are_those_with_no_recipe_ordered_by_impressions(root):
    _demand(root, [("lolin-s3", 30), ("heltec-wifi-lora-32-v4", 19), ("m5cardputer", 999)])
    (root / "data" / "recipes" / "m5cardputer__x").mkdir(parents=True)
    (root / "data" / "recipes" / "m5cardputer__x" / "recipe.md").write_text("---\nid: m5cardputer__x\nboard: m5cardputer\nfirmware: x\n---\n")
    boards = admit_sources.discover_boards(root, NOW)
    ids = [b for b, _name in boards]
    assert ids[:2] == ["lolin-s3", "heltec-wifi-lora-32-v4"] and "m5cardputer" not in ids
    assert ids[2:] == sorted(ids[2:])                       # no impressions: by id, deterministic
    assert dict(boards)["lolin-s3"] == "LOLIN S3"


def test_the_slot_rotates_by_utc_hour_through_every_board():
    boards = [("a", "A"), ("b", "B"), ("c", "C")]
    seen = {admit_sources.discover_slot(NOW + timedelta(hours=h), boards) for h in range(3)}
    assert seen == {("a", "A"), ("b", "B"), ("c", "C")}


def test_board_from_targets_prefers_the_named_board_only_when_a_target_names_it():
    boards = board_alias.atlas_boards(REPO)
    res = {"targets": [{"kind": "platformio", "token": "esp32-s3-devkitc-1", "url": "u1"},
                       {"kind": "platformio", "token": "lolin_s3", "url": "u2"}]}
    assert device_evidence.board_from_targets(res, boards)[0] == "esp32-s3-devkitc-1"           # today's choice
    assert device_evidence.board_from_targets(res, boards, prefer="lolin-s3") == (
        "lolin-s3", {"rank": 1, "kind": "platformio", "token": "lolin_s3", "url": "u2", "soc": boards["lolin-s3"]["soc"],
                     "line": None, "extra": {}})
    assert device_evidence.board_from_targets(res, boards, prefer="heltec-wifi-lora-32-v4")[0] == "esp32-s3-devkitc-1"


def test_a_board_search_hit_is_admitted_with_its_first_recipe_on_that_board(root, monkeypatch, live_discover):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    _demand(root, [("lolin-s3", 30)])
    board, name = admit_sources.discover_slot(NOW, admit_sources.discover_boards(root, NOW))
    assert board == "lolin-s3"
    metas = {_search_path(name): _hits("c/stage"),
             "repos/c/stage": _meta("c/stage", stars=80, description="An ESP32-S3 stage light controller", rid=71),
             "repos/c/stage/git/trees/main?recursive=1": _pio_tree(),
             "repos/c/stage/readme": _readme("Built for the LOLIN S3 (also builds for the DevKitC).")}   # the guard's receipt (2026-12-10)
    ctx, asked = _counting_ctx(root, metas, Budget(max_calls=150, clock=lambda: 0.0))
    res = stage_admit.run(ctx, budget=3, raw=_raw(TWO_BOARDS_INI))
    assert res.admitted == 1, res.summary
    recipe = root / "data/recipes/lolin-s3__stage/recipe.md"
    assert recipe.exists() and "Evidence check v4 PASS" in recipe.read_text()
    assert not (root / "data/recipes/esp32-s3-devkitc-1__stage").exists()
    assert "stage: +record (source: discover:lolin-s3)" in res.summary
    assert "discover: lolin-s3 (1 hits)" in res.summary
    assert [p for p in asked if p.startswith("search/")] == [_search_path(name)]


def test_without_build_evidence_naming_the_board_the_recipe_is_todays_choice(root, monkeypatch, live_discover):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    _demand(root, [("lolin-s3", 30)])
    _board, name = admit_sources.discover_slot(NOW, admit_sources.discover_boards(root, NOW))
    metas = {_search_path(name): _hits("c/stage"),
             "repos/c/stage": _meta("c/stage", stars=80, description="An ESP32-S3 stage light controller", rid=71),
             "repos/c/stage/git/trees/main?recursive=1": _pio_tree(),
             "repos/c/stage/readme": _readme("Runs on an ESP32-S3-DevKitC-1.")}            # the guard's receipt (2026-12-10)
    ctx, _ = _counting_ctx(root, metas, Budget(max_calls=150, clock=lambda: 0.0))
    res = stage_admit.run(ctx, budget=3, raw=_raw(DEVKIT_ONLY_INI))
    assert res.admitted == 1 and (root / "data/recipes/esp32-s3-devkitc-1__stage/recipe.md").exists(), res.summary
    assert "stage: +record (source: discover:lolin-s3)" in res.summary


def test_a_launcher_candidate_keeps_todays_choice(root, monkeypatch, live_discover):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [_entry("Stage", "https://github.com/c/stage", category=None)])
    _demand(root, [("lolin-s3", 30)])
    _board, name = admit_sources.discover_slot(NOW, admit_sources.discover_boards(root, NOW))
    metas = {_search_path(name): _hits(),
             "repos/c/stage": _meta("c/stage", stars=80, description="An ESP32-S3 stage light controller", rid=71),
             "repos/c/stage/git/trees/main?recursive=1": _pio_tree(),
             "repos/c/stage/readme": _readme("Runs on an ESP32-S3-DevKitC-1.")}            # the guard's receipt (2026-12-10)
    ctx, _ = _counting_ctx(root, metas, Budget(max_calls=150, clock=lambda: 0.0))
    res = stage_admit.run(ctx, budget=3, raw=_raw(TWO_BOARDS_INI))
    assert res.admitted == 1 and (root / "data/recipes/esp32-s3-devkitc-1__stage/recipe.md").exists(), res.summary


def test_a_failed_search_is_named_and_the_lane_runs_on(root, monkeypatch, live_discover):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    _demand(root, [("lolin-s3", 30)])
    _board, name = admit_sources.discover_slot(NOW, admit_sources.discover_boards(root, NOW))
    ctx, _ = _counting_ctx(root, {_search_path(name): {"__status__": "HTTP 422: validation"}}, Budget(clock=lambda: 0.0))
    res = stage_admit.run(ctx, budget=3)
    assert not res.needs_human and "discover: lolin-s3 search failed (HTTP 422: validation)" in res.summary


def test_the_kill_switch_turns_the_source_off_without_a_call(root, monkeypatch, live_discover):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    _demand(root, [("lolin-s3", 30)])
    ctx, asked = _counting_ctx(root, {}, Budget(clock=lambda: 0.0))
    ctx.env = {"JR_ADMIT_DISCOVER": "0"}
    res = stage_admit.run(ctx, budget=3)
    assert not [p for p in asked if p.startswith("search/")] and "discover: off (JR_ADMIT_DISCOVER=0)" in res.summary
