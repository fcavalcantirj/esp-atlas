"""The adafruit × form_factor resolver (demand work resolver-3c85c6dc44efd38765becd29).

The catalog's adafruit form factors are the vendor's own board lines (feather, qt-py, itsybitsy, metro, ...). The
Learn guide a board record cites for the whole record (`learn.adafruit.com/<guide>`, its Overview) states the series a
board belongs to: "The Adafruit Sparkle Motion Mini is part of our series of "Sparkle Motion" boards". The extractor
reads that one statement and nothing else (cite-or-omit): the series as the page names it, as a catalog slug
(`sparkle-motion`); a page that names none, or two different ones, grounds nothing. The backfill reads the guide the
board itself cites, never a guessed one. Fixtures: jr/fixtures/doc_resolvers/adafruit/ (pages as served, SOURCES.md)."""
from __future__ import annotations

import datetime as dt
import shutil
import sys
from pathlib import Path

import pytest

import board_backfill
import board_cooldown
import stage_backfill
from vendor_extractors import adafruit

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "adafruit"
MINI = "adafruit-sparkle-motion-mini"
MINI_GUIDE = "https://learn.adafruit.com/adafruit-sparkle-motion-mini"
TODAY = "2026-12-06"


def _page(name: str) -> str:
    return board_backfill._visible_text((FIX / f"{name}.html").read_text())


@pytest.mark.parametrize("board_id", [
    "adafruit-sparkle-motion",          # "is the flagship in our series of "Sparkle Motion" boards"
    "adafruit-sparkle-motion-mini",     # "is part of our series of "Sparkle Motion" boards"
    "adafruit-sparkle-motion-stick",    # "is part of our series of "Sparkle Motion" boards"
])
def test_the_guide_states_the_series_the_board_belongs_to(board_id):
    assert adafruit.extract_form_factor(_page(board_id)) == "sparkle-motion"


def test_a_guide_that_states_no_series_grounds_nothing():
    assert adafruit.extract_form_factor(_page("adafruit-qt-py-esp32-s3")) is None


@pytest.mark.parametrize("text", [
    "",
    'The Adafruit X is part of our series of "Sparkle Motion" boards. '
    'The Adafruit Y is part of our series of "Feather" boards.',          # two series: which is this board's? omit
    "This board is part of a series of tutorials about LEDs.",            # no named series of boards
    'We have a whole series of "Sparkle Motion" videos.',                 # not a board's series statement
])
def test_anything_but_one_stated_series_is_omitted(text):
    assert adafruit.extract_form_factor(text) is None


def test_the_series_is_written_as_a_catalog_slug():
    assert adafruit.extract_form_factor('The Adafruit Z is part of our series of “QT Py” boards') == "qt-py"
    twice = 'The Adafruit A is part of our series of "Sparkle Motion" boards. ' * 2
    assert adafruit.extract_form_factor(twice) == "sparkle-motion"     # the same series twice is one statement


def test_the_guide_is_the_one_the_board_itself_cites():
    whole = {"sources": [{"field": "*", "url": MINI_GUIDE}]}
    assert adafruit.guide_candidates(whole) == [MINI_GUIDE]
    assert adafruit.guide_candidates({"getting_started": MINI_GUIDE + "/overview"}) == [MINI_GUIDE]
    assert adafruit.guide_candidates({"sources": [{"field": "display", "url": MINI_GUIDE}]}) == []  # an accessory's?
    two = {"sources": [{"field": "*", "url": MINI_GUIDE},
                       {"field": "*", "url": "https://learn.adafruit.com/adafruit-sparkle-motion"}]}
    assert adafruit.guide_candidates(two) == []                          # which one is the board's? omit
    assert adafruit.guide_candidates({}) == []


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, src: Path, board_id: str = MINI) -> Path:
    path = tmp_path / "data" / "boards" / "adafruit" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(src, path)
    return path


def _fetch(pages: dict, asked: list | None = None):
    def fetch(url):
        if asked is not None:
            asked.append(url)
        return {"ok": True, "status": 200, "text": pages[url]} if url in pages else \
               {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


def _mini_guide() -> dict:
    return {MINI_GUIDE: (FIX / f"{MINI}.html").read_text()}


def test_backfill_writes_the_series_cited_to_the_guide(tmp_path):
    path = _board(tmp_path, FIX / f"{MINI}.board.md")
    before = path.read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(_mini_guide()), TODAY,
                                          fields=("form_factor",))
    assert entry["status"] == "backfilled" and entry["written"] == ["form_factor"]
    assert entry["url"] == MINI_GUIDE and entry["citations"] == {"form_factor": MINI_GUIDE}
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["form_factor"] == "sparkle-motion"
    assert fm["sources"][-1] == {"field": "form_factor", "url": MINI_GUIDE, "verified": TODAY}
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    old, _ = parse_frontmatter_text(before)
    assert old["sources"] == fm["sources"][:-1]                       # existing citations untouched
    assert {k: v for k, v in fm.items() if k not in ("sources", "form_factor")} == \
        {k: v for k, v in old.items() if k != "sources"}


def test_a_guide_without_a_series_is_a_read_doc_with_nothing_groundable(tmp_path):
    path = _board(tmp_path, FIX / f"{MINI}.board.md")
    before = path.read_text()
    page = (FIX / "adafruit-qt-py-esp32-s3.html").read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({MINI_GUIDE: page}), TODAY,
                                          fields=("form_factor",))
    assert entry["status"] == "skipped" and entry["reason"] == "nothing-groundable"
    assert entry["url"] == MINI_GUIDE
    assert entry["field_reasons"]["form_factor"]["learn_guide"] == "field_absent"
    assert path.read_text() == before


def test_a_board_that_has_its_form_factor_never_fetches_the_guide(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-qt-py-esp32-s3\ntype: board\nbrand: adafruit\nsoc: esp32-s3\nform_factor: qt-py\n"
                   "sources:\n- field: '*'\n  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3\n"
                   "  verified: '2026-09-11'\n---\n\nbody\n")
    path = _board(tmp_path, src, board_id="adafruit-qt-py-esp32-s3")
    asked: list = []
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}, asked), TODAY, fields=("form_factor",))
    assert entry["status"] == "complete" and asked == []


def test_other_vendors_never_have_form_factor_on_their_worklist(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: esp32-devkitc\ntype: board\nbrand: espressif\nsoc: esp32\n"
                   "download_mode: auto\nusb_serial: cp2102n\ngetting_started: https://x\n"
                   "images:\n  pinout: https://x/p.png\n---\n\nbody\n")
    path = tmp_path / "data" / "boards" / "espressif" / "esp32-devkitc" / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(src, path)
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}), TODAY)
    assert entry["status"] == "complete"


# ─── the tick: published only once a person puts it under the gate ───────────────────────────────

class _Budget:
    def wrap(self, fn, label):
        return fn

    def remaining_calls(self):
        return 100

    def remaining_seconds(self):
        return 10_000


class _Ctx:
    def __init__(self, root):
        self.root, self.budget, self.dry_run = root, _Budget(), False
        self.now = dt.datetime(2026, 12, 6, 5, 0)


def test_the_stage_does_not_publish_form_factor_while_it_is_not_gated(tmp_path):
    assert "form_factor" not in board_backfill.GATED_FIELDS        # jr/gated_fields.json is human-only
    rel = f"data/boards/adafruit/{MINI}/board.md"
    _board(tmp_path, FIX / f"{MINI}.board.md")
    before = (tmp_path / rel).read_text()
    asked: list = []
    stage_backfill.run(_Ctx(tmp_path), budget=1, fetch=_fetch(_mini_guide(), asked))
    assert (tmp_path / rel).read_text().count("form_factor:") == before.count("form_factor:")
    assert MINI_GUIDE not in asked


def test_a_board_cooled_without_a_doc_url_does_not_wake_for_an_unpublished_field(tmp_path):
    # the Sparkle Motion Mini misses its photo and cites no product page: it cools doc-unreachable with no url; its
    # guide (form_factor's page) must not lift that cooldown while the stage cannot publish form_factor
    path = _board(tmp_path, FIX / f"{MINI}.board.md")
    assert stage_backfill._doc_candidates(path, tmp_path / "data") == []


def test_once_gated_what_the_stage_publishes_passes_the_trusted_claims_gate(tmp_path, monkeypatch):
    sys.path[:0] = [str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]
    import check_claims
    gated = check_claims.BACKFILL_FIELDS + ("form_factor",)
    monkeypatch.setattr(check_claims, "BACKFILL_FIELDS", gated)
    monkeypatch.setattr(board_backfill, "GATED_FIELDS", gated)
    monkeypatch.setattr(stage_backfill, "PUBLISHED_FIELDS", stage_backfill.PUBLISHED_FIELDS + ("form_factor",))
    rel = f"data/boards/adafruit/{MINI}/board.md"
    _board(tmp_path, FIX / f"{MINI}.board.md")
    base = (tmp_path / rel).read_text()
    fetch = _fetch(_mini_guide())
    res = stage_backfill.run(_Ctx(tmp_path), budget=1, fetch=fetch)
    assert res.paths == [rel]
    head = (tmp_path / rel).read_text()
    verdict = check_claims.check_board_backfill(base, head, REPO / "data", fetch, TODAY)
    assert verdict["verdict"] == check_claims.PASS and verdict["fields"] == ["form_factor"], verdict
    assert board_cooldown.RELPATH not in res.paths


def test_the_manual_run_never_writes_an_ungated_field(tmp_path):
    # `python3 jr/board_backfill.py` opens its own PR: a board whose only fill is form_factor would carry no gated field,
    # and the merger (scripts/data_merge.py) refuses such a change, blocking the gated fills beside it
    rel = f"boards/adafruit/{MINI}/board.md"
    _board(tmp_path, FIX / f"{MINI}.board.md")
    before = (tmp_path / "data" / rel).read_text()
    report = board_backfill.run(data_root=tmp_path / "data", fetch=_fetch(_mini_guide()), today=TODAY)
    assert report["backfilled"] == []
    assert (tmp_path / "data" / rel).read_text() == before
