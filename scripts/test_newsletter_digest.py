"""Tests for scripts/newsletter_digest.py (SPEC-monetization.md §7): the offline preview of the weekly "new firmware for
your board" email, built deterministically from docs/telemetry/recipes-seen.json (recipes first seen in the week, served
ones only), with no LLM copy. It never sends: the Vercel cron does. Throwaway trees, never the real data/ tree."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import newsletter_digest as nd

BOARD = """---
id: {bid}
type: board
brand: acme
name: {name}
sources:
- field: '*'
  url: https://acme.example/{bid}
  verified: '2026-11-01'
---
"""
FIRMWARE = """---
id: {fid}
type: firmware
name: {name}
url: https://github.com/o/{fid}
category: multi
socs:
- esp32
sources:
- field: '*'
  url: https://github.com/o/{fid}
  verified: '2026-11-01'
---
"""
RECIPE = """---
id: {bid}__{fid}
type: recipe
board: {bid}
firmware: {fid}
status: {status}
sources:
- field: '*'
  url: https://github.com/o/{fid}
  verified: '2026-11-01'
---
"""


def _put(repo: Path, rel: str, text: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


SEEN = "docs/telemetry/recipes-seen.json"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    for bid, name in [("board-a", "Board A"), ("board-b", "Board B")]:
        _put(r, f"data/boards/acme/{bid}/board.md", BOARD.format(bid=bid, name=name))
    for fid, name in [("fw-old", "Old FW"), ("fw-1", "Alpha"), ("fw-2", "Beta"), ("fw-3", "Gamma"), ("fw-q", "Quarantined"),
                      ("fw-late", "Late")]:
        _put(r, f"data/firmware/{fid}/firmware.md", FIRMWARE.format(fid=fid, name=name))
    recipes = [("board-a", "fw-old", "known-good"), ("board-a", "fw-1", "known-good"), ("board-a", "fw-2", "reported"),
               ("board-b", "fw-3", "build-target"), ("board-b", "fw-q", "unverified"), ("board-a", "fw-late", "reported")]
    for bid, fid, status in recipes:
        _put(r, f"data/recipes/{bid}__{fid}/recipe.md", RECIPE.format(bid=bid, fid=fid, status=status))
    _put(r, "data/quarantine.json", json.dumps({"version": 1, "recipes": {"board-b__fw-q": {"reason": "x"}}}))
    # The week of Monday 2026-11-30 covers first-seen dates 2026-11-23 .. 2026-11-29.
    _put(r, SEEN, json.dumps({"version": 1, "recipes": {
        "board-a__fw-old": "2026-11-10",         # before the window
        "board-a__fw-1": "2026-11-23",           # first day of the window
        "board-a__fw-2": "2026-11-29",           # last day of the window
        "board-b__fw-3": "2026-11-24",           # build-target: not served as a recipe page
        "board-b__fw-q": "2026-11-25",           # quarantined: not served
        "board-a__fw-late": "2026-11-30",        # the Monday itself: next week's
        "board-z__fw-gone": "2026-11-26",        # its recipe was deleted: not served
    }}))
    return r


def test_the_week_is_the_monday_of_the_day_and_the_seven_days_before_it():
    assert nd.week("2026-11-30") == ("2026-11-30", "2026-11-23", "2026-11-30")
    assert nd.week("2026-12-03") == ("2026-11-30", "2026-11-23", "2026-11-30")     # any day of the week: same window
    assert nd.week("2026-12-06") == ("2026-11-30", "2026-11-23", "2026-11-30")
    assert nd.week("2026-12-07") == ("2026-12-07", "2026-11-30", "2026-12-07")


def test_the_digest_lists_only_served_recipes_first_seen_in_the_window(repo):
    digests = nd.build_digests(repo, "2026-11-23", "2026-11-30")
    assert list(digests) == ["board-a"]
    d = digests["board-a"]
    assert d["board_name"] == "Board A"
    assert [(f["id"], f["name"], f["status"]) for f in d["firmware"]] == [("fw-1", "Alpha", "known-good"), ("fw-2", "Beta", "reported")]
    assert [f["id"] for f in nd.build_digests(repo, "2026-11-30", "2026-12-07")["board-a"]["firmware"]] == ["fw-late"]


def test_outside_the_window_nothing(repo):
    assert nd.build_digests(repo, "2026-12-07", "2026-12-14") == {}


def test_no_seen_file_is_a_refusal(repo):
    (repo / SEEN).unlink()
    with pytest.raises(nd.DigestError):
        nd.build_digests(repo, "2026-11-23", "2026-11-30")


def test_the_email_is_deterministic_and_carries_the_unsubscribe_placeholder(repo):
    d = nd.build_digests(repo, "2026-11-23", "2026-11-30")["board-a"]
    one, two = nd.compose("board-a", d), nd.compose("board-a", d)
    assert one == two
    assert one["subject"] == "New firmware for Board A: Alpha, Beta"
    assert "https://esp-atlas.com/firmware/fw-1" in one["text"] and "https://esp-atlas.com/parts/board-a" in one["text"]
    assert "{{{RESEND_UNSUBSCRIBE_URL}}}" in one["text"] and "{{{RESEND_UNSUBSCRIBE_URL}}}" in one["html"]


def test_the_shared_fixture_is_what_compose_writes():
    """The TS route (apps/web/lib/newsletter-digest.test.ts) asserts the same fixture: one email, two languages."""
    fx = json.loads((Path(__file__).resolve().parent / "fixtures" / "newsletter" / "digest-expected.json").read_text())
    for case in fx["cases"]:
        assert nd.compose(case["board"], case["digest"]) == case["expected"]


def test_the_preview_prints_the_plan(repo, capsys):
    assert nd.main(["--repo", str(repo), "--week", "2026-12-02"]) == 0
    out = capsys.readouterr().out
    assert "week of 2026-11-30" in out and "board:board-a" in out and "New firmware for Board A: Alpha, Beta" in out


def test_there_is_no_send(repo, capsys):
    """Owner, 2026-12-01: no second Resend key, ever. The digest sends from Vercel; this script only previews."""
    with pytest.raises(SystemExit) as e:
        nd.main(["--repo", str(repo), "--send"])
    assert e.value.code == 2
    assert not hasattr(nd, "resend_http")
