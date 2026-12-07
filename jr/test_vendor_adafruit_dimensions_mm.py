"""The adafruit × dimensions_mm resolver (demand work resolver-0cc6631792bcf99e9934f54b).

adafruit's Learn guides (the vendor doc resolver's pages) never state a board's size; its product page
(`www.adafruit.com/product/<n>`, which the board record already cites) does, in its Technical Details
("Product Dimensions: 52.4mm x 22.8mm x 7.2mm / 2.1" x 0.9" x 0.3""). The extractor reads that line and
nothing else (cite-or-omit); the backfill fetches the product page the board itself cites, never a guessed one.
Fixtures: jr/fixtures/doc_resolvers/adafruit/ (pages as served, SOURCES.md)."""
from __future__ import annotations

import datetime as dt
import shutil
import sys
from pathlib import Path

import pytest

import board_backfill
import stage_backfill
from vendor_extractors import adafruit

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "adafruit"
S2_TFT = "https://www.adafruit.com/product/5300"
TODAY = "2026-11-28"


def _page(board_id: str) -> str:
    return board_backfill._visible_text((FIX / f"{board_id}.html").read_text())


@pytest.mark.parametrize("board_id, dims", [
    ("adafruit-feather-esp32-s2-tft", [52.4, 22.8, 7.2]),           # "52.4mm x 22.8mm x 7.2mm"
    ("adafruit-feather-esp32-s2-reverse-tft", [52.0, 23.0, 9.7]),   # "52.0mm x 23.0mm x 9.7mm"
    ("adafruit-feather-esp32-s3-tft", [52.5, 22.8, 9.5]),           # "52.5mm x 22.8mm x 9.5mm"
])
def test_the_product_page_dimensions_are_read_as_the_page_states_them(board_id, dims):
    assert adafruit.extract_dimensions_mm(_page(board_id)) == dims


def test_a_product_page_that_states_no_dimensions_grounds_nothing():
    assert adafruit.extract_dimensions_mm(_page("adafruit-feather-esp32-c6")) is None


@pytest.mark.parametrize("text", [
    "",
    'Product Dimensions: 2.1" x 0.9" x 0.3"',                                     # inches only: never converted
    "Product Dimensions: 52.4mm x 22.8mm x 7.2mm. Product Dimensions: 30.0mm x 20.0mm",  # two products: ambiguous
    "The display is 25mm x 14mm",                                                 # not the product's size line
])
def test_anything_but_one_stated_product_size_is_omitted(text):
    assert adafruit.extract_dimensions_mm(text) is None


def test_two_dimension_statement_keeps_two_values():
    assert adafruit.extract_dimensions_mm("Product Dimensions: 25.4mm x 17.8mm / 1.0\" x 0.7\"") == [25.4, 17.8]


def test_the_product_page_is_the_one_the_board_itself_cites():
    fm = {"sources": [{"field": "*", "url": S2_TFT}, {"field": "*", "url": "https://learn.adafruit.com/x"}]}
    assert adafruit.product_page_candidates(fm) == [S2_TFT]
    assert adafruit.product_page_candidates({"sources": [{"url": "https://learn.adafruit.com/x"}]}) == []
    two = {"sources": [{"url": S2_TFT}, {"url": "https://www.adafruit.com/product/5345"}]}
    assert adafruit.product_page_candidates(two) == []                   # which one is the board? omit
    same = {"sources": [{"field": "*", "url": S2_TFT}, {"field": "usb_serial", "url": S2_TFT}]}
    assert adafruit.product_page_candidates(same) == [S2_TFT]


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, src: Path, brand: str = "adafruit", board_id: str = "adafruit-feather-esp32-s2-tft") -> Path:
    path = tmp_path / "data" / "boards" / brand / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(src, path)
    return path


def _fetch(pages: dict):
    def fetch(url):
        return {"ok": True, "status": 200, "text": pages[url]} if url in pages else \
               {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


def _s2_tft_page() -> str:
    return (FIX / "adafruit-feather-esp32-s2-tft.html").read_text()


def test_backfill_writes_the_dimensions_cited_to_the_product_page(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-feather-esp32-s2-tft.board.md")
    before = path.read_text()
    # this board's images block has a pinout and no photo: since 2026-12-05 the same page also grounds its photo
    # (jr/test_vendor_images_photo.py); here only the size is under test
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({S2_TFT: _s2_tft_page()}), TODAY,
                                          fields=("dimensions_mm",))
    assert entry["status"] == "backfilled"
    assert entry["written"] == ["dimensions_mm"]
    assert entry["url"] == S2_TFT and entry["citations"] == {"dimensions_mm": S2_TFT}
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["dimensions_mm"] == [52.4, 22.8, 7.2]
    assert fm["sources"][-1] == {"field": "dimensions_mm", "url": S2_TFT, "verified": TODAY}
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    old, _ = parse_frontmatter_text(before)
    assert old["sources"] == fm["sources"][:-1]                       # existing citations untouched
    assert {k: v for k, v in fm.items() if k not in ("sources", "dimensions_mm")} == \
        {k: v for k, v in old.items() if k != "sources"}


def test_a_product_page_without_dimensions_is_a_read_doc_with_nothing_groundable(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-feather-esp32-s2-tft.board.md")
    before = path.read_text()
    page = (FIX / "adafruit-feather-esp32-c6.html").read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({S2_TFT: page}), TODAY,
                                          fields=("dimensions_mm",))      # (that page also states a photo)
    assert entry["status"] == "skipped" and entry["reason"] == "nothing-groundable"
    assert entry["url"] == S2_TFT                       # the cooldown remembers the page it read
    assert path.read_text() == before


def test_an_unreachable_product_page_is_doc_unreachable(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-feather-esp32-s2-tft.board.md")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}), TODAY)
    assert entry["status"] == "skipped" and entry["reason"] == "doc-unreachable"
    assert entry["field_reasons"]["dimensions_mm"]["product_page"] == "doc_unreachable"


def test_one_cited_document_per_board_per_run(tmp_path):
    # a mapped board whose Learn guide grounds a gated field this run: the product page waits for a later
    # run, so every field a backfill PR adds for the board cites the one url the trusted gate re-derives
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-metro-esp32-s3\ntype: board\nbrand: adafruit\nsoc: esp32-s3\n"
                   f"sources:\n- field: '*'\n  url: {S2_TFT}\n  verified: '2026-09-11'\n---\n\nbody\n")
    path = _board(tmp_path, src, board_id="adafruit-metro-esp32-s3")
    guide = board_backfill.VENDOR_DOC_RESOLVERS["adafruit"]("adafruit-metro-esp32-s3", "esp32-s3")[0]
    asked = []
    pages = {guide: "<p>Adafruit Metro ESP32-S3 guide.</p>", S2_TFT: _s2_tft_page()}

    def fetch(url):
        asked.append(url)
        return _fetch(pages)(url)
    entry = board_backfill.backfill_board(path, tmp_path / "data", fetch, TODAY, write=False,
                                          fields=stage_backfill.PUBLISHED_FIELDS)
    assert entry["written"] == ["getting_started"] and entry["url"] == guide
    assert S2_TFT not in asked


def test_other_vendors_never_have_dimensions_on_their_worklist(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: esp32-devkitc\ntype: board\nbrand: espressif\nsoc: esp32\n"
                   "download_mode: auto\nusb_serial: cp2102n\ngetting_started: https://x\n"
                   "images:\n  pinout: https://x/p.png\n---\n\nbody\n")
    path = _board(tmp_path, src, brand="espressif", board_id="esp32-devkitc")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}), TODAY,
                                          fields=stage_backfill.PUBLISHED_FIELDS)
    assert entry["status"] == "complete"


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
        self.now = dt.datetime(2026, 11, 28, 5, 0)


def test_what_the_stage_publishes_passes_the_trusted_claims_gate(tmp_path):
    sys.path[:0] = [str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]
    import check_claims
    rel = "data/boards/adafruit/adafruit-feather-esp32-s2-tft/board.md"
    _board(tmp_path, FIX / "adafruit-feather-esp32-s2-tft.board.md")
    base = (tmp_path / rel).read_text()
    fetch = _fetch({S2_TFT: _s2_tft_page()})
    res = stage_backfill.run(_Ctx(tmp_path), budget=1, fetch=fetch)
    assert res.paths == [rel]
    verdict = check_claims.check_board_backfill(base, (tmp_path / rel).read_text(), REPO / "data", fetch, TODAY)
    assert verdict["verdict"] == check_claims.PASS, verdict


def test_a_board_cooled_without_a_doc_url_wakes_once_its_product_page_is_a_source(tmp_path):
    # This record misses download_mode as well as dimensions_mm, and cites its Learn guide: since #2253's download_mode
    # field source, its guide's Factory Reset page is a candidate too, after the product page (FIELD_SOURCES order);
    # since 2026-12-05 its pinout-only images block misses a photo, so the product page is listed again for images.
    path = _board(tmp_path, FIX / "adafruit-feather-esp32-s2-tft.board.md")
    assert stage_backfill._doc_candidates(path, tmp_path / "data") == [
        S2_TFT, "https://learn.adafruit.com/adafruit-esp32-s2-tft-feather/factory-reset", S2_TFT]


# ─── adversarial review fixes (2026-11-28) ───────────────────────────────────────────────────────

def test_only_a_whole_record_citation_names_the_boards_product_page():
    # a product link cited for one field (an accessory's page for `display`, `power`, ...) is not the board's
    accessory = {"sources": [{"field": "display", "url": S2_TFT}]}
    assert adafruit.product_page_candidates(accessory) == []
    both = {"sources": [{"field": "*", "url": S2_TFT}, {"field": "power", "url": "https://www.adafruit.com/product/258"}]}
    assert adafruit.product_page_candidates(both) == [S2_TFT]


def test_a_board_citing_no_product_page_says_so_rather_than_unreachable(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-funhouse\ntype: board\nbrand: adafruit\nsoc: esp32-s2\n---\n\nbody\n")
    path = _board(tmp_path, src, board_id="adafruit-funhouse")
    asked = []

    def fetch(url):
        asked.append(url)
        return _fetch({})(url)
    entry = board_backfill.backfill_board(path, tmp_path / "data", fetch, TODAY, fields=("dimensions_mm",))
    assert entry["field_reasons"]["dimensions_mm"]["product_page"] == board_backfill.NO_SOURCE_PAGE
    assert asked == []


def test_a_board_that_has_its_dimensions_stays_cooled_without_a_doc_url(tmp_path):
    # its product page is never fetched (nothing to ground there), so it cannot lift a doc-unreachable cooldown
    # (2026-12-04: the product page also grounds images, so the board has those too; 2026-12-05: a photo, since a
    # pinout-only block is still missing its photo)
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-feather-esp32-s2\ntype: board\nbrand: adafruit\nsoc: esp32-s2\n"
                   "images:\n  photo: https://www.adafruit.com/images/480x360/5000-12.jpg\n"
                   f"dimensions_mm:\n- 50.8\n- 22.8\nsources:\n- field: '*'\n  url: {S2_TFT}\n  verified: '2026-09-11'\n"
                   "---\n\nbody\n")
    path = _board(tmp_path, src, board_id="adafruit-feather-esp32-s2")
    assert stage_backfill._doc_candidates(path, tmp_path / "data") == []


def test_a_usb_serial_withheld_for_review_does_not_block_the_product_page(tmp_path, monkeypatch):
    import board_corroboration
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-metro-esp32-s3\ntype: board\nbrand: adafruit\nsoc: esp32-s3\n"
                   "getting_started: https://learn.adafruit.com/adafruit-metro-esp32-s3\n"
                   f"sources:\n- field: '*'\n  url: {S2_TFT}\n  verified: '2026-09-11'\n---\n\nbody\n")
    path = _board(tmp_path, src, board_id="adafruit-metro-esp32-s3")
    guide = board_backfill.VENDOR_DOC_RESOLVERS["adafruit"]("adafruit-metro-esp32-s3", "esp32-s3")[0]
    pages = {guide: "<p>The board has a CP2102N USB to serial converter.</p>", S2_TFT: _s2_tft_page()}
    monkeypatch.setattr(board_corroboration, "needs_review", lambda a: ["usb_serial"])
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY, write=False,
                                          fields=stage_backfill.PUBLISHED_FIELDS)
    # 2026-12-04: the same product page also states the board's photo; both cite it
    assert entry["written"] == ["images", "dimensions_mm"] and entry["url"] == S2_TFT
    assert entry["needs_review"] == ["usb_serial"]


# ─── the board that cites only its Learn guide (demand work resolver-cccfbf4d131803d86b892949, 2026-12-07) ────────
# Six adafruit boards cite their Learn guide and no product page, so the product page above was never read for them.
# The guide itself names the board's product page: its one product badged "Primary" (an accessory is "Featured").
# A guide with two primaries (a board and its kit) names no one page: omitted. Fixtures fetched 2026-12-07.

GUIDE = {"adafruit-funhouse": "https://learn.adafruit.com/adafruit-funhouse",
         "adafruit-magtag": "https://learn.adafruit.com/adafruit-magtag",
         "adafruit-qualia-esp32-s3": "https://learn.adafruit.com/adafruit-qualia-esp32-s3-for-rgb666-displays",
         "adafruit-qt-py-esp32": "https://learn.adafruit.com/adafruit-qt-py-esp32-pico",
         "adafruit-pycamera-s3": "https://learn.adafruit.com/adafruit-memento-camera-board",
         "adafruit-sparkle-motion-stick": "https://learn.adafruit.com/adafruit-sparkle-motion-stick"}
PRODUCT = {"adafruit-funhouse": "https://www.adafruit.com/product/4985",
           "adafruit-magtag": "https://www.adafruit.com/product/4800",
           "adafruit-qualia-esp32-s3": "https://www.adafruit.com/product/5800",
           "adafruit-qt-py-esp32": "https://www.adafruit.com/product/5395",
           "adafruit-pycamera-s3": "https://www.adafruit.com/product/5420"}     # "MEMENTO - ... - Bare Board"


def _raw(name: str) -> str:
    return (FIX / name).read_text()


@pytest.mark.parametrize("board_id, dims", [
    ("adafruit-magtag", [80.0, 53.5, 12.0]),            # "Product Dimensions: 80.0mm x 53.5mm x 12.0mm"
    ("adafruit-qualia-esp32-s3", [57.3, 44.4, 7.1]),    # "Product Dimensions: 57.3mm x 44.4mm x 7.1mm"
    ("adafruit-qt-py-esp32", [22.0, 17.9, 5.9]),        # "Product Dimensions: 22.0mm x 17.9mm x 5.9mm"
    ("adafruit-funhouse", [85.0, 56.0, 10.8]),          # "Dimensions: Overall length: 85mm Width: 56mm Height: 10.8mm"
    ("adafruit-pycamera-s3", [63.6, 63.3, 13.0]),       # "Product Dimensions: 63.6mm x 63.3mm x 13.0mm"
])
def test_more_product_pages_are_read_as_they_state_their_size(board_id, dims):
    assert adafruit.extract_dimensions_mm(_page(board_id)) == dims


def test_a_product_page_with_an_empty_technical_details_grounds_nothing():
    assert adafruit.extract_dimensions_mm(_page("adafruit-metro-esp32-s3")) is None


@pytest.mark.parametrize("text", [
    "Dimensions: Overall length: 85mm",                                         # one side is not a size
    "Dimensions: Overall length: 85mm Width: 56mm. Product Dimensions: 30.0mm x 20.0mm",  # two sizes: ambiguous
])
def test_a_length_width_statement_is_omitted_unless_it_is_the_one_size(text):
    assert adafruit.extract_dimensions_mm(text) is None


@pytest.mark.parametrize("board_id", ["adafruit-funhouse", "adafruit-magtag", "adafruit-qualia-esp32-s3",
                                      "adafruit-qt-py-esp32", "adafruit-pycamera-s3"])
def test_the_guide_names_its_one_primary_product(board_id):
    raw = _raw(f"{board_id}.guide.html")
    assert adafruit.located_product_page(raw, GUIDE[board_id]) == PRODUCT[board_id]


def test_a_guide_with_two_primary_products_names_none():
    # the Sparkle Motion Stick guide badges the board (6332) and its enclosure kit (6333) both "Primary"
    raw = _raw("adafruit-sparkle-motion-stick.guide.html")
    assert adafruit.located_product_page(raw, GUIDE["adafruit-sparkle-motion-stick"]) is None


def test_a_product_page_is_its_own_page():
    assert adafruit.located_product_page(_s2_tft_page(), S2_TFT) == S2_TFT


def test_a_guide_naming_no_primary_product_names_none():
    assert adafruit.located_product_page('<a class="product-title" href="https://www.adafruit.com/product/4399">x</a>',
                                         GUIDE["adafruit-funhouse"]) is None


def test_the_size_page_is_the_cited_product_page_else_the_cited_guide():
    assert adafruit.size_page_candidates({"sources": [{"field": "*", "url": S2_TFT},
                                                      {"field": "*", "url": GUIDE["adafruit-magtag"]}]}) == [S2_TFT]
    fm, _ = board_backfill.parse_frontmatter(FIX / "adafruit-magtag.board.md")
    assert adafruit.size_page_candidates(fm) == [GUIDE["adafruit-magtag"]]
    assert adafruit.size_page_candidates({"sources": [{"field": "display", "url": GUIDE["adafruit-magtag"]}]}) == []
    two = {"sources": [{"field": "*", "url": GUIDE["adafruit-magtag"]}, {"field": "*", "url": GUIDE["adafruit-funhouse"]}]}
    assert adafruit.size_page_candidates(two) == []                      # which guide is the board's? omit


def _guide_pages(board_id: str) -> dict:
    return {GUIDE[board_id]: _raw(f"{board_id}.guide.html"), PRODUCT[board_id]: _raw(f"{board_id}.html")}


def test_backfill_writes_the_size_from_the_product_page_its_guide_names(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-magtag.board.md", board_id="adafruit-magtag")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(_guide_pages("adafruit-magtag")), TODAY,
                                          fields=("dimensions_mm",))
    assert entry["status"] == "backfilled" and entry["written"] == ["dimensions_mm"]
    assert entry["url"] == PRODUCT["adafruit-magtag"]                  # cited: the page that states it, not the guide
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["dimensions_mm"] == [80.0, 53.5, 12.0]
    assert fm["sources"][-1] == {"field": "dimensions_mm", "url": PRODUCT["adafruit-magtag"], "verified": TODAY}


def test_a_guide_naming_no_one_product_page_is_a_read_doc_with_no_source_page(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-sparkle-motion-stick\ntype: board\nbrand: adafruit\nsoc: esp32\n"
                   f"sources:\n- field: '*'\n  url: {GUIDE['adafruit-sparkle-motion-stick']}\n  verified: '2026-09-11'\n"
                   "---\n\nbody\n")
    path = _board(tmp_path, src, board_id="adafruit-sparkle-motion-stick")
    before = path.read_text()
    pages = {GUIDE["adafruit-sparkle-motion-stick"]: _raw("adafruit-sparkle-motion-stick.guide.html")}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY, fields=("dimensions_mm",))
    assert entry["status"] == "skipped" and entry["reason"] == "nothing-groundable"
    assert entry["url"] == GUIDE["adafruit-sparkle-motion-stick"]
    assert entry["field_reasons"]["dimensions_mm"]["product_page"] == board_backfill.NO_SOURCE_PAGE
    assert path.read_text() == before


def test_an_unreachable_named_product_page_is_doc_unreachable(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-magtag.board.md", board_id="adafruit-magtag")
    pages = {GUIDE["adafruit-magtag"]: _raw("adafruit-magtag.guide.html")}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY, fields=("dimensions_mm",))
    assert entry["status"] == "skipped"
    assert entry["field_reasons"]["dimensions_mm"]["product_page"] == "doc_unreachable"


def test_a_page_that_grounded_nothing_does_not_hold_the_run(tmp_path):
    # the QT Py ESP32 Pico misses download_mode too, and its guide's Factory Reset page states no ROM steps: that
    # page is read first every run and grounds nothing, so it must not keep the product page waiting forever
    path = _board(tmp_path, FIX / "adafruit-qt-py-esp32.board.md", board_id="adafruit-qt-py-esp32")
    pages = {**_guide_pages("adafruit-qt-py-esp32"),
             "https://learn.adafruit.com/adafruit-qt-py-esp32-pico/factory-reset":
                 _raw("adafruit-qt-py-esp32.factory-reset.html")}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY, write=False,
                                          fields=("download_mode", "dimensions_mm"))
    assert entry["written"] == ["dimensions_mm"] and entry["url"] == PRODUCT["adafruit-qt-py-esp32"]
    assert entry["values"]["dimensions_mm"] == [22.0, 17.9, 5.9]
    assert "learn_factory_reset" in entry["field_reasons"]["download_mode"]


def test_a_page_that_grounded_a_value_still_holds_the_run(tmp_path):
    # one cited document per board per run: once a page grounds a field, a field another page states waits
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-funhouse\ntype: board\nbrand: adafruit\nsoc: esp32-s2\n"
                   f"getting_started: {GUIDE['adafruit-funhouse']}\n---\n\nbody\n")
    path = _board(tmp_path, src, board_id="adafruit-funhouse")
    asked = []
    pages = {**_guide_pages("adafruit-funhouse"),
             "https://learn.adafruit.com/adafruit-funhouse/factory-reset": _raw("adafruit-funhouse.factory-reset.html")}

    def fetch(url):
        asked.append(url)
        return _fetch(pages)(url)
    entry = board_backfill.backfill_board(path, tmp_path / "data", fetch, TODAY, write=False,
                                          fields=("download_mode", "dimensions_mm"))
    assert entry["written"] == ["download_mode"]
    assert PRODUCT["adafruit-funhouse"] not in asked


def test_a_guide_only_board_wakes_from_a_no_url_cooldown(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-magtag.board.md", board_id="adafruit-magtag")
    assert GUIDE["adafruit-magtag"] in stage_backfill._doc_candidates(path, tmp_path / "data")


def test_a_guide_only_board_publishes_through_the_trusted_gate(tmp_path):
    sys.path[:0] = [str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]
    import check_claims
    rel = "data/boards/adafruit/adafruit-magtag/board.md"
    _board(tmp_path, FIX / "adafruit-magtag.board.md", board_id="adafruit-magtag")
    base = (tmp_path / rel).read_text()
    fetch = _fetch(_guide_pages("adafruit-magtag"))
    res = stage_backfill.run(_Ctx(tmp_path), budget=1, fetch=fetch)
    assert res.paths == [rel]
    head = (tmp_path / rel).read_text()
    assert board_backfill.parse_frontmatter(tmp_path / rel)[0]["dimensions_mm"] == [80.0, 53.5, 12.0]
    verdict = check_claims.check_board_backfill(base, head, REPO / "data", fetch, TODAY)
    assert verdict["verdict"] == check_claims.PASS, verdict


def test_a_later_field_reading_a_guide_that_named_no_page_reads_that_guide(tmp_path, monkeypatch):
    # adversarial review 2026-12-07: field A's guide names no one product page (the run remembers the guide as read);
    # field B lists that guide. B must read the guide's own text, never the previous page's (or None).
    from vendor_extractors import FieldSource
    guide, seen = GUIDE["adafruit-sparkle-motion-stick"], []
    monkeypatch.setitem(board_backfill.FIELD_SOURCES, "adafruit", {
        "download_mode": FieldSource("a", lambda fm: [guide], lambda text: None, locate=adafruit.located_product_page),
        "usb_serial": FieldSource("b", lambda fm: [guide], lambda text: seen.append(text)),
    })
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-sparkle-motion-stick\ntype: board\nbrand: adafruit\nsoc: esp32\n---\n\nbody\n")
    path = _board(tmp_path, src, board_id="adafruit-sparkle-motion-stick")
    pages = {guide: _raw("adafruit-sparkle-motion-stick.guide.html")}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY, write=False,
                                          fields=("download_mode", "usb_serial"))
    assert entry["field_reasons"]["download_mode"]["a"] == board_backfill.NO_SOURCE_PAGE
    assert len(seen) == 1 and seen[0] == board_backfill._visible_text(pages[guide])
