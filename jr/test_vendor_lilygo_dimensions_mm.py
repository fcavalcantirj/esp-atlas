"""The lilygo × dimensions_mm resolver (demand work resolver-a40bfd32be39c7b1342bade7).

lilygo's store page (`lilygo.cc/products/<slug>`, the vendor doc resolver's page) never states a board's size in text;
the product's page on LILYGO's documentation site (`wiki.lilygo.cc/products/<series>/<slug>/`) does, as the
"Dimensions" row of its specification table ("Dimensions 100 × 68 × 11 mm"). The extractor reads that row and nothing
else (cite-or-omit); the backfill reads the wiki page of the board's own product, never a guessed one.
Fixtures: jr/fixtures/doc_resolvers/lilygo/ (pages as served, SOURCES.md)."""
from __future__ import annotations

import datetime as dt
import shutil
import sys
from pathlib import Path

import pytest

import board_backfill
import stage_backfill
from vendor_extractors import lilygo

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "lilygo"
T_DECK_WIKI = "https://wiki.lilygo.cc/products/t-deck-series/t-deck/"
TODAY = "2026-12-21"


def _extract(board_id: str) -> list[float] | None:
    url = f"{lilygo.WIKI_BASE}/{lilygo.WIKI_PATHS[board_id]}/"
    return lilygo.extract_dimensions_mm((FIX / f"{board_id}.html").read_text(), url)


def _row(label: str, *cells: str) -> str:
    tds = "".join(f'<td style="text-align:center;">{c}</td>' for c in (label, *cells))
    return f"<table><tbody><tr>{tds}</tr></tbody></table>"


@pytest.mark.parametrize("board_id, dims", [
    ("lilygo-t-deck", [100.0, 68.0, 11.0]),              # "Dimensions 100 × 68 × 11 mm"
    ("lilygo-t-embed", [95.4, 36.4]),                    # "Dimensions 95.4 × 36.4 mm"
    ("lilygo-t-watch-s3", [51.5, 42.0, 20.0]),           # "Dimensions 51.5 × 42 × 20 mm (without strap)"
    ("lilygo-t-beam-supreme", [114.0, 33.0, 28.0]),      # "Dimensions 114 × 33 × 28 mm"
    ("lilygo-t5-epaper-s3-pro", [129.0, 69.0, 11.0]),    # "Dimensions 129 × 69 × 11 mm"
])
def test_the_wiki_dimensions_row_is_read_as_the_page_states_it(board_id, dims):
    assert _extract(board_id) == dims


@pytest.mark.parametrize("board_id", ["lilygo-t-display-s3", "lilygo-t-beam", "lilygo-t-display",
                                      "lilygo-t-display-s3-amoled", "lilygo-t-dongle-s3"])
def test_a_wiki_page_with_only_a_dimension_drawing_grounds_nothing(board_id):
    assert _extract(board_id) is None


@pytest.mark.parametrize("raw", [
    "",
    _row("Dimensions", "2.8 × 1.3 inch"),                                # not millimetres: never converted
    _row("Dimensions", "100 × 68 × 11 mm") + _row("Dimensions", "95.4 × 36.4 mm"),  # two sizes: ambiguous
    _row("Active Area", "19.8*44.22mm"),                                 # a display's area, not the board's size
    _row("Battery Dimensions", "50 × 30 × 6 mm"),                        # another part's size, not the board's
    _row("Package Dimensions", "120 × 80 × 20 mm"),
    _row("Dimensions", "100 × 68 × 11 mm", "105 × 70 × 12 mm"),          # a comparison row: which one is this board?
    _row("Dimensions", "100 mm"),                                        # one side is not a size
    _row("Dimensions", "100 × 68 mm, 120 × 80 mm with case"),            # more than the one size in the cell
    "<p>Dimensions 100 × 68 × 11 mm</p>",                                # prose, not the spec table's row
    "<h2>Dimension Diagram</h2><p>100 × 68 mm</p>",                      # a drawing's heading
])
def test_anything_but_one_stated_board_size_is_omitted(raw):
    assert lilygo.extract_dimensions_mm(raw, T_DECK_WIKI) is None


def test_the_same_size_stated_twice_is_one_size():
    raw = _row("Dimensions", "51.5 × 42 × 20 mm") + _row("Dimensions", "51.5 x 42 x 20 mm")
    assert lilygo.extract_dimensions_mm(raw, T_DECK_WIKI) == [51.5, 42, 20]


def test_a_note_after_the_size_is_part_of_the_cell():
    assert lilygo.extract_dimensions_mm(_row("Dimensions", "51.5 × 42 × 20 mm (without strap)"), T_DECK_WIKI) == \
        [51.5, 42, 20]


def test_the_wiki_page_is_the_one_of_the_boards_own_product():
    assert lilygo.wiki_page_candidates({"id": "lilygo-t-deck"}) == [T_DECK_WIKI]
    assert lilygo.wiki_page_candidates({"id": "lilygo-t-qt-pro"}) == []        # the wiki has no T-QT Pro page
    assert lilygo.wiki_page_candidates({}) == []


def test_every_mapped_wiki_page_is_a_catalog_lilygo_board():
    catalog = {p.name for p in (REPO / "data" / "boards" / "lilygo").iterdir() if p.is_dir()}
    assert set(lilygo.WIKI_PATHS) <= catalog


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, src: Path, board_id: str = "lilygo-t-deck") -> Path:
    path = tmp_path / "data" / "boards" / "lilygo" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(src, path)
    return path


def _fetch(pages: dict):
    def fetch(url):
        return {"ok": True, "status": 200, "text": pages[url]} if url in pages else \
               {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


def _t_deck_page() -> str:
    return (FIX / "lilygo-t-deck.html").read_text()


def test_backfill_writes_the_dimensions_cited_to_the_wiki_page(tmp_path):
    path = _board(tmp_path, FIX / "lilygo-t-deck.board.md")
    before = path.read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({T_DECK_WIKI: _t_deck_page()}), TODAY,
                                          fields=("dimensions_mm",))
    assert entry["status"] == "backfilled"
    assert entry["written"] == ["dimensions_mm"]
    assert entry["url"] == T_DECK_WIKI and entry["citations"] == {"dimensions_mm": T_DECK_WIKI}
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["dimensions_mm"] == [100.0, 68.0, 11.0]
    assert fm["sources"][-1] == {"field": "dimensions_mm", "url": T_DECK_WIKI, "verified": TODAY}
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    old, _ = parse_frontmatter_text(before)
    assert old["sources"] == fm["sources"][:-1]                       # existing citations untouched
    assert {k: v for k, v in fm.items() if k not in ("sources", "dimensions_mm")} == \
        {k: v for k, v in old.items() if k != "sources"}


def test_a_wiki_page_without_dimensions_is_a_read_doc_with_nothing_groundable(tmp_path):
    path = _board(tmp_path, FIX / "lilygo-t-deck.board.md")
    before = path.read_text()
    page = (FIX / "lilygo-t-display-s3.html").read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({T_DECK_WIKI: page}), TODAY,
                                          fields=("dimensions_mm",))
    assert entry["status"] == "skipped" and entry["reason"] == "nothing-groundable"
    assert entry["url"] == T_DECK_WIKI                  # the cooldown remembers the page it read
    assert path.read_text() == before


def test_an_unreachable_wiki_page_is_doc_unreachable(tmp_path):
    path = _board(tmp_path, FIX / "lilygo-t-deck.board.md")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}), TODAY, fields=("dimensions_mm",))
    assert entry["status"] == "skipped" and entry["reason"] == "doc-unreachable"
    assert entry["field_reasons"]["dimensions_mm"]["wiki_page"] == "doc_unreachable"


def test_a_board_with_no_wiki_page_says_so_rather_than_unreachable(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: lilygo-t-qt-pro\ntype: board\nbrand: lilygo\nsoc: esp32-s3\n---\n\nbody\n")
    path = _board(tmp_path, src, board_id="lilygo-t-qt-pro")
    asked = []

    def fetch(url):
        asked.append(url)
        return _fetch({})(url)
    entry = board_backfill.backfill_board(path, tmp_path / "data", fetch, TODAY, fields=("dimensions_mm",))
    assert entry["field_reasons"]["dimensions_mm"]["wiki_page"] == board_backfill.NO_SOURCE_PAGE
    assert not any("wiki.lilygo.cc" in u for u in asked)


def test_the_wiki_page_joins_the_boards_doc_candidates(tmp_path):
    path = _board(tmp_path, FIX / "lilygo-t-deck.board.md")
    assert stage_backfill._doc_candidates(path, tmp_path / "data") == [
        "https://lilygo.cc/products/t-deck", T_DECK_WIKI]


# ─── the tick publishes it, and the trusted gate re-derives it ───────────────────────────────────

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
        self.now = dt.datetime(2026, 12, 21, 5, 0)


def test_what_the_stage_publishes_passes_the_trusted_claims_gate(tmp_path):
    sys.path[:0] = [str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]
    import check_claims
    rel = "data/boards/lilygo/lilygo-t-deck/board.md"
    _board(tmp_path, FIX / "lilygo-t-deck.board.md")
    base = (tmp_path / rel).read_text()
    fetch = _fetch({T_DECK_WIKI: _t_deck_page()})
    res = stage_backfill.run(_Ctx(tmp_path), budget=1, fetch=fetch)
    assert res.paths == [rel]
    verdict = check_claims.check_board_backfill(base, (tmp_path / rel).read_text(), REPO / "data", fetch, TODAY)
    assert verdict["verdict"] == check_claims.PASS, verdict
