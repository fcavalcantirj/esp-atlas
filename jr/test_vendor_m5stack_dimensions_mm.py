"""The m5stack × dimensions_mm resolver (demand work resolver-a33ba4d618af789b189390cc).

m5stack's docs pages (the page each board record cites for the whole record) state the board's size in one row of
their spec table: `<tr><td>Product Size</td> <td>54.0 x 54.0 x 28.6mm</td></tr>` (the Basic writes "54.0 × 54.0 × 17.0
mm"). The "Package Size" row beside it is the box, never the board. The extractor reads that row, and the prose "The
product size is …" some pages add, and returns [length, width, height] as the page states them. A page whose every
"product size" is not one size in millimetres grounds nothing (cite-or-omit): the CoreS3's cell names two ("Whole set
(CoreS3+DinBase)" and "Main unit (CoreS3)"), the AtomS3's prose says 13.0mm high where its row says 12.9mm. No m5stack
field source read the size until now: `dimensions_mm` was never on an m5stack board's worklist. Fixtures:
jr/fixtures/doc_resolvers/m5stack/ (SOURCES.md)."""
from __future__ import annotations

import datetime as dt
import shutil
import sys
from pathlib import Path

import pytest

import board_backfill
import stage_backfill
from vendor_extractors import FIELD_SOURCES, m5stack

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "m5stack"
TODAY = "2026-12-30"
FIRE = "https://docs.m5stack.com/en/core/fire"


def _raw(name: str) -> str:
    return (FIX / f"{name}.html").read_text(encoding="utf-8")


# ─── the extractor ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id, dims", [
    ("m5stack-fire", [54.0, 54.0, 28.6]),        # "54.0 x 54.0 x 28.6mm"
    ("m5stack-core-aws", [54.0, 54.0, 23.5]),    # "54.0 x 54.0 x 23.5mm"
    ("m5stack-cores3-se", [54.0, 54.0, 16.5]),   # "54.0 x 54.0 x 16.5mm"
    ("m5stick-s3", [48.0, 24.0, 15.0]),          # "48.0 x 24.0 x 15.0mm"
    ("m5stack-core", [54.0, 54.0, 17.0]),        # "54.0 × 54.0 × 17.0 mm"
    ("m5stick-c", [48.2, 25.5, 13.7]),           # "48.2 x 25.5 x 13.7mm"
    ("m5stick-cplus", [48.0, 24.0, 13.5]),       # "48.0 x 24.0 x 13.5mm"
])
def test_the_product_size_row_is_read_as_the_page_states_it(board_id, dims):
    assert m5stack.extract_dimensions_mm(_raw(board_id), "https://docs.m5stack.com/en/core/x") == dims


@pytest.mark.parametrize("board_id", ["m5stack-cores3", "m5atoms3"])
def test_a_page_without_one_stated_product_size_grounds_nothing(board_id):
    # CoreS3: one cell, two sizes (the set and the main unit); AtomS3: prose 13.0mm high, its row 12.9mm
    assert m5stack.extract_dimensions_mm(_raw(board_id), "https://docs.m5stack.com/en/core/x") is None


ROW = "<table><tbody><tr><td>Product Size</td> <td>{}</td></tr></tbody></table>"


@pytest.mark.parametrize("raw", [
    "",
    "<p>A board.</p>",                                                            # no size at all
    "<tr><td>Package Size</td> <td>94.8 x 65.4 x 25.3mm</td></tr>",               # the box, not the board
    ROW.format('2.1" x 0.9" x 0.3"'),                                              # inches: never converted
    ROW.format("54.0 x 54.0 x 17.0"),                                              # no unit stated
    ROW.format("54.0 x 54.0 x 17.0mm <br> 69.0 x 54.0 x 31.5mm"),                  # two sizes in one cell
    "<tr><td>Product Size</td> <td>54.0 x 54.0mm</td> <td>48.0 x 24.0mm</td></tr>",  # a comparison row
    ROW.format("54.0 x 54.0 x 17.0mm") + ROW.format("48.0 x 24.0 x 13.5mm"),       # two rows, two sizes
    ROW.format("54.0 x 54.0 x 17.0mm") + "<p>See the product size chart.</p>",     # a mention that states no size
    "<nav><p>The product size is 10.0 x 10.0mm</p></nav><p>A board.</p>",          # site chrome is not the page
])
def test_anything_but_one_stated_product_size_is_omitted(raw):
    assert m5stack.extract_dimensions_mm(raw, "https://docs.m5stack.com/en/core/x") is None


def test_the_same_size_stated_twice_is_one_size():
    raw = ROW.format("24.0 x 24.0 x 9.5mm") + "<p>The product size is 24.0 x 24.0 x 9.5mm, small.</p>"
    assert m5stack.extract_dimensions_mm(raw, "https://docs.m5stack.com/en/core/x") == [24.0, 24.0, 9.5]


@pytest.mark.parametrize("raw", [
    ROW.format("54.0 &times; 54.0 &times; 17.0&nbsp;mm"),                         # entities are the text they show
    '<tr><th>Product Size</th> <td style="x">54.0 x 54.0 x 17.0mm</td></tr>',     # a header cell, an attribute
    "<p>The product size is 54.0 x 54.0 x 17.0mm.</p>",                           # prose alone
])
def test_the_size_is_read_however_the_page_marks_it_up(raw):
    assert m5stack.extract_dimensions_mm(raw, "https://x") == [54.0, 54.0, 17.0]


def test_a_two_dimension_size_keeps_two_values():
    assert m5stack.extract_dimensions_mm(ROW.format("23.5 x 12.0mm"), "https://x") == [23.5, 12.0]


def test_the_page_is_the_one_the_board_cites_for_the_whole_record_or_its_size():
    fm = {"sources": [{"field": "*", "url": FIRE}, {"field": "aka", "url": "https://docs.m5stack.com/en/core/basic"}]}
    assert m5stack.dimensions_page_candidates(fm) == [FIRE]
    assert m5stack.dimensions_page_candidates({"sources": [{"field": "dimensions_mm", "url": FIRE}]}) == [FIRE]
    two = {"sources": [{"field": "*", "url": FIRE}, {"field": "*", "url": "https://docs.m5stack.com/en/core/basic"}]}
    assert m5stack.dimensions_page_candidates(two) == []                   # which one is the board's? omit
    assert m5stack.dimensions_page_candidates({"sources": [{"field": "*", "url": "https://shop.m5stack.com/x"}]}) == []


def test_it_is_registered_as_the_m5stack_dimensions_source():
    src = FIELD_SOURCES["m5stack"]["dimensions_mm"]
    assert src.extract is m5stack.extract_dimensions_mm and src.html
    assert src.candidates is m5stack.dimensions_page_candidates


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _fetch(pages: dict):
    def fetch(url):
        return {"ok": True, "status": 200, "text": pages[url]} if url in pages else \
               {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


def _board(tmp_path: Path, board_id: str = "m5stack-fire") -> Path:
    # the record frozen before any size backfill (SOURCES.md): the live one is complete once the tick fills it
    path = tmp_path / "data" / "boards" / "m5stack" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(FIX / f"{board_id}.board.md", path)
    return path


def test_backfill_writes_the_size_cited_to_the_boards_doc_page(tmp_path):
    path = _board(tmp_path)
    before = path.read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({FIRE: _raw("m5stack-fire")}), TODAY,
                                          fields=("dimensions_mm",))
    assert entry["status"] == "backfilled" and entry["written"] == ["dimensions_mm"]
    assert entry["citations"] == {"dimensions_mm": FIRE}
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["dimensions_mm"] == [54.0, 54.0, 28.6]
    assert fm["sources"][-1] == {"field": "dimensions_mm", "url": FIRE, "verified": TODAY}
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    old, _ = parse_frontmatter_text(before)
    assert old["sources"] == fm["sources"][:-1]                       # existing citations untouched
    assert {k: v for k, v in fm.items() if k not in ("sources", "dimensions_mm")} == \
        {k: v for k, v in old.items() if k != "sources"}


def test_a_doc_page_without_one_size_writes_nothing(tmp_path):
    path = _board(tmp_path)
    before = path.read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({FIRE: _raw("m5stack-cores3")}), TODAY,
                                          fields=("dimensions_mm",))
    assert entry["status"] == "skipped" and entry["reason"] == "nothing-groundable"
    assert path.read_text() == before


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
        self.now = dt.datetime(2026, 12, 30, 5, 0)


def test_what_the_stage_publishes_passes_the_trusted_claims_gate(tmp_path):
    sys.path[:0] = [str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]
    import check_claims
    rel = "data/boards/m5stack/m5stack-fire/board.md"
    _board(tmp_path)
    base = (tmp_path / rel).read_text()
    # the vendor doc resolver's page and the cited page are the same document as served
    pages = {u: _raw("m5stack-fire") for u in board_backfill.VENDOR_DOC_RESOLVERS["m5stack"]("m5stack-fire", "esp32")}
    fetch = _fetch({**pages, FIRE: _raw("m5stack-fire")})
    res = stage_backfill.run(_Ctx(tmp_path), budget=1, fetch=fetch)
    assert res.paths == [rel]
    fm, _ = board_backfill.parse_frontmatter(tmp_path / rel)
    assert fm["dimensions_mm"] == [54.0, 54.0, 28.6]
    verdict = check_claims.check_board_backfill(base, (tmp_path / rel).read_text(), REPO / "data", fetch, TODAY)
    assert verdict["verdict"] == check_claims.PASS, verdict
