"""The adafruit × download_mode resolver (demand work resolver-997b68a379143d15090ef38a).

adafruit's Learn guide overview (the vendor doc resolver's page) never states how to enter the ESP32-S2/S3 ROM
bootloader; the guide's own "Factory Reset" page (`learn.adafruit.com/<guide>/factory-reset`) does, under
"Step 2. Enter ROM bootloader mode": "... To enter the bootloader: Press and hold the BOOT/DFU button down. Don't let
go of it yet! Press and release the Reset button. ... Now you can release the BOOT/DFU button." The extractor
quotes that whole step as the page writes it, from the heading to the release, so a board's own precondition (the
FunHouse's "Turn on the On/Off switch") is never cut, and nothing else (cite-or-omit); the backfill reads the Factory Reset
page of the one Learn guide the board record itself cites. Fixtures: jr/fixtures/doc_resolvers/adafruit/
(pages as served, SOURCES.md)."""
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
TODAY = "2026-11-29"
FUNHOUSE_RESET = "https://learn.adafruit.com/adafruit-funhouse/factory-reset"
QTPY_S3_RESET = "https://learn.adafruit.com/adafruit-qt-py-esp32-s3/factory-reset"
# copied from the pages: everything under "Step 2. Enter ROM bootloader mode" up to the release
_INTRO = ("Entering the ROM bootloader is easy. Complete the following steps. Before you start, make sure your "
          "ESP32-S2/S3 is plugged into USB port to your computer using a data/sync cable. Charge-only cables will not "
          "work! ")
_SEQUENCE = ("To enter the bootloader: Press and hold the BOOT/DFU button down. Don't let go of it yet! Press and "
             "release the Reset button. You should still have the BOOT/DFU button pressed while you do this. "
             "Now you can release the BOOT/DFU button")
STEPS = _INTRO + _SEQUENCE                     # QT Py ESP32-S3, Feather ESP32-S2 TFT
FUNHOUSE_STEPS = (_INTRO + "Turn on the On/Off switch - check that you see the OK light on so you know the board is "
                  "powered, a prerequisite! " + _SEQUENCE)


def _raw(name: str) -> str:
    return (FIX / f"{name}.factory-reset.html").read_text(encoding="utf-8")


def _page(name: str) -> str:
    return board_backfill._visible_text(_raw(name))


# ─── the extractor ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id, steps", [
    ("adafruit-funhouse", FUNHOUSE_STEPS),        # ESP32-S2, its "Turn on the On/Off switch" precondition kept
    ("adafruit-qt-py-esp32-s3", STEPS),           # ESP32-S3
    ("adafruit-feather-esp32-s2-tft", STEPS),     # ESP32-S2
])
def test_the_factory_reset_page_rom_bootloader_step_is_quoted_whole_as_written(board_id, steps):
    assert adafruit.extract_download_mode(_page(board_id)) == {"mode": "manual", "steps": steps}


def test_a_factory_reset_page_without_the_rom_bootloader_steps_grounds_nothing():
    # QT Py ESP32 Pico (CH9102 bridge): its Factory Reset page never states a ROM bootloader button sequence
    assert adafruit.extract_download_mode(_page("adafruit-qt-py-esp32")) is None


ROM = "Step 2. Enter ROM bootloader mode Entering the ROM bootloader is easy. "
SEQ = ("To enter the bootloader: Press and hold the BOOT/DFU button down. Don't let go of it yet! "
       "Press and release the Reset button. Now you can release the BOOT/DFU button. ")


@pytest.mark.parametrize("text", [
    "",
    SEQ,                                                                  # no ROM bootloader heading: whose bootloader?
    ROM + "x " * 400 + SEQ,                                               # the heading is not this sequence's
    ROM + "To enter UF2 bootloader mode, plug in the board into a USB cable with data/sync capability. "
          "Press the reset button once, wait till the RGB LED turns purple, then quickly press the reset button again.",
    ROM + "To enter the bootloader: Press and hold the BOOT/DFU button down. Don't let go of it yet! "
          "Now you can release the BOOT/DFU button. ",                    # no Reset press: a half-instruction
    ROM + "To enter the bootloader: Press and hold the BOOT button down. Press and release the Reset button. "
          "Now you can release the DFU button. ",                         # releases a button it never held
    ROM + SEQ + ROM + SEQ.replace("BOOT/DFU", "BOOT0"),                   # two different sequences: ambiguous
])
def test_anything_but_one_stated_rom_bootloader_sequence_is_omitted(text):
    assert adafruit.extract_download_mode(text) is None


def test_the_same_sequence_stated_twice_is_one_statement():
    assert adafruit.extract_download_mode(ROM + SEQ + ROM + SEQ)["steps"] == (
        "Entering the ROM bootloader is easy. To enter the bootloader: Press and hold the BOOT/DFU button down. Don't let go of it yet! Press and release the Reset button. "
        "Now you can release the BOOT/DFU button")


# ─── the page: the board's own Learn guide ────────────────────────────────────────────────────────

def test_the_page_is_the_factory_reset_page_of_the_guide_the_board_cites():
    fm = {"getting_started": "https://learn.adafruit.com/adafruit-funhouse",
          "sources": [{"field": "*", "url": "https://learn.adafruit.com/adafruit-funhouse"},
                      {"field": "getting_started", "url": "https://learn.adafruit.com/adafruit-funhouse"}]}
    assert adafruit.factory_reset_candidates(fm) == [FUNHOUSE_RESET]
    sub = {"sources": [{"field": "*", "url": "https://learn.adafruit.com/adafruit-funhouse/overview"}]}
    assert adafruit.factory_reset_candidates(sub) == [FUNHOUSE_RESET]


def test_no_guide_or_several_guides_name_no_page():
    assert adafruit.factory_reset_candidates({}) == []
    assert adafruit.factory_reset_candidates({"sources": [{"field": "*", "url": "https://www.adafruit.com/product/4985"}]}) == []
    two = {"getting_started": "https://learn.adafruit.com/adafruit-funhouse",
           "sources": [{"field": "*", "url": "https://learn.adafruit.com/adafruit-magtag"}]}
    assert adafruit.factory_reset_candidates(two) == []                 # which guide is the board's? omit


def test_a_guide_cited_for_one_other_field_is_never_read():
    # a Learn guide cited for `io.power_out` or `display` may be an accessory's (a FeatherWing): not the board's
    accessory = {"sources": [{"field": "display", "url": "https://learn.adafruit.com/adafruit-2-8-tft-featherwing"}]}
    assert adafruit.factory_reset_candidates(accessory) == []


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, src: Path, board_id: str) -> Path:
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


def test_backfill_writes_download_mode_cited_to_the_factory_reset_page(tmp_path):
    # FunHouse has no vendor doc resolver mapping: the Factory Reset page of its cited guide is the one page read
    path = _board(tmp_path, FIX / "adafruit-funhouse.board.md", "adafruit-funhouse")
    before = path.read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data",
                                          _fetch({FUNHOUSE_RESET: _raw("adafruit-funhouse")}), TODAY)
    assert entry["status"] == "backfilled"
    assert entry["written"] == ["download_mode"]
    assert entry["url"] == FUNHOUSE_RESET and entry["citations"] == {"download_mode": FUNHOUSE_RESET}
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["download_mode"] == {"mode": "manual", "steps": FUNHOUSE_STEPS}
    assert fm["sources"][-1] == {"field": "download_mode", "url": FUNHOUSE_RESET, "verified": TODAY}
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    old, _ = parse_frontmatter_text(before)
    assert old["sources"] == fm["sources"][:-1]                         # existing citations untouched
    assert {k: v for k, v in fm.items() if k not in ("sources", "download_mode")} == \
        {k: v for k, v in old.items() if k != "sources"}


def test_a_mapped_board_reads_its_overview_then_its_factory_reset_page(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-qt-py-esp32-s3.board.md", "adafruit-qt-py-esp32-s3")
    guide = board_backfill.VENDOR_DOC_RESOLVERS["adafruit"]("adafruit-qt-py-esp32-s3", "esp32-s3")[0]
    pages = {guide: "<p>Adafruit QT Py ESP32-S3 overview.</p>", QTPY_S3_RESET: _raw("adafruit-qt-py-esp32-s3")}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY, write=False,
                                          fields=stage_backfill.PUBLISHED_FIELDS)
    assert entry["written"] == ["download_mode"] and entry["url"] == QTPY_S3_RESET
    assert entry["values"] == {"download_mode": {"mode": "manual", "steps": STEPS}}


def test_a_factory_reset_page_without_the_steps_is_a_read_doc_with_nothing_groundable(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-funhouse.board.md", "adafruit-funhouse")
    before = path.read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data",
                                          _fetch({FUNHOUSE_RESET: _raw("adafruit-qt-py-esp32")}), TODAY)
    assert entry["status"] == "skipped" and entry["reason"] == "nothing-groundable"
    assert entry["url"] == FUNHOUSE_RESET                               # the cooldown remembers the page it read
    assert entry["field_reasons"]["download_mode"]["learn_factory_reset"] == "no_pattern_match"
    assert path.read_text() == before


def test_an_unreachable_factory_reset_page_is_doc_unreachable(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-funhouse.board.md", "adafruit-funhouse")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}), TODAY)
    assert entry["status"] == "skipped" and entry["reason"] == "doc-unreachable"
    assert entry["field_reasons"]["download_mode"]["learn_factory_reset"] == "doc_unreachable"


def test_a_board_citing_no_guide_says_so_and_fetches_nothing(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-funhouse\ntype: board\nbrand: adafruit\nsoc: esp32-s2\n---\n\nbody\n")
    path = _board(tmp_path, src, "adafruit-funhouse")
    asked = []
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}, asked), TODAY,
                                          fields=("download_mode",))
    assert entry["field_reasons"]["download_mode"]["learn_factory_reset"] == board_backfill.NO_SOURCE_PAGE
    assert not any("learn.adafruit.com" in u for u in asked)


def test_one_cited_document_per_board_per_run(tmp_path):
    # the overview grounds a gated field this run (usb_serial): the Factory Reset page waits for a later run, so
    # every field a backfill PR adds for the board cites the one url the trusted gate re-derives
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-qt-py-esp32-s3\ntype: board\nbrand: adafruit\nsoc: esp32-s3\n"
                   "getting_started: https://learn.adafruit.com/adafruit-qt-py-esp32-s3\n---\n\nbody\n")
    path = _board(tmp_path, src, "adafruit-qt-py-esp32-s3")
    guide = board_backfill.VENDOR_DOC_RESOLVERS["adafruit"]("adafruit-qt-py-esp32-s3", "esp32-s3")[0]
    asked = []
    pages = {guide: "<p>It uses the native USB Serial/JTAG controller.</p>",
             QTPY_S3_RESET: _raw("adafruit-qt-py-esp32-s3")}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages, asked), TODAY, write=False,
                                          fields=stage_backfill.PUBLISHED_FIELDS)
    assert entry["written"] == ["usb_serial"] and entry["url"] == guide
    assert QTPY_S3_RESET not in asked


def test_a_usb_serial_withheld_for_review_does_not_block_the_factory_reset_page(tmp_path, monkeypatch):
    import board_corroboration
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-qt-py-esp32-s3\ntype: board\nbrand: adafruit\nsoc: esp32-s3\n"
                   "getting_started: https://learn.adafruit.com/adafruit-qt-py-esp32-s3\n---\n\nbody\n")
    path = _board(tmp_path, src, "adafruit-qt-py-esp32-s3")
    guide = board_backfill.VENDOR_DOC_RESOLVERS["adafruit"]("adafruit-qt-py-esp32-s3", "esp32-s3")[0]
    pages = {guide: "<p>It uses the native USB Serial/JTAG controller.</p>",
             QTPY_S3_RESET: _raw("adafruit-qt-py-esp32-s3")}
    monkeypatch.setattr(board_corroboration, "needs_review", lambda a: ["usb_serial"])
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY, write=False,
                                          fields=stage_backfill.PUBLISHED_FIELDS)
    assert entry["written"] == ["download_mode"] and entry["url"] == QTPY_S3_RESET
    assert entry["needs_review"] == ["usb_serial"]


def test_other_vendors_have_no_field_source(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: esp32-devkitc\ntype: board\nbrand: espressif\nsoc: esp32\n"
                   "getting_started: https://learn.adafruit.com/adafruit-funhouse\n---\n\nbody\n")
    path = tmp_path / "data" / "boards" / "espressif" / "esp32-devkitc" / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(src, path)
    asked = []
    board_backfill.backfill_board(path, tmp_path / "data", _fetch({}, asked), TODAY, write=False,
                                  fields=("download_mode",))
    assert FUNHOUSE_RESET not in asked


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
        self.now = dt.datetime(2026, 11, 29, 5, 0)


def test_what_the_stage_publishes_passes_the_trusted_claims_gate(tmp_path):
    sys.path[:0] = [str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]
    import check_claims
    rel = "data/boards/adafruit/adafruit-funhouse/board.md"
    _board(tmp_path, FIX / "adafruit-funhouse.board.md", "adafruit-funhouse")
    base = (tmp_path / rel).read_text()
    fetch = _fetch({FUNHOUSE_RESET: _raw("adafruit-funhouse")})
    res = stage_backfill.run(_Ctx(tmp_path), budget=1, fetch=fetch)
    assert res.paths == [rel]
    verdict = check_claims.check_board_backfill(base, (tmp_path / rel).read_text(), REPO / "data", fetch, TODAY)
    assert verdict["verdict"] == check_claims.PASS, verdict


def test_a_board_cooled_without_a_doc_url_wakes_once_its_factory_reset_page_is_a_source(tmp_path):
    path = _board(tmp_path, FIX / "adafruit-funhouse.board.md", "adafruit-funhouse")
    # (2026-12-07: it misses dimensions_mm too, and its cited guide is the page its size is located from)
    assert stage_backfill._doc_candidates(path, tmp_path / "data") == [
        "https://learn.adafruit.com/adafruit-funhouse", FUNHOUSE_RESET]


def test_a_board_that_has_its_download_mode_stays_cooled_without_a_doc_url(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-funhouse\ntype: board\nbrand: adafruit\nsoc: esp32-s2\n"
                   "download_mode:\n  mode: auto\n"
                   "dimensions_mm:\n- 85.0\n- 56.0\n"   # (2026-12-07: else its guide is the page its size is located from)
                   "getting_started: https://learn.adafruit.com/adafruit-funhouse\n---\n\nbody\n")
    path = _board(tmp_path, src, "adafruit-funhouse")
    assert stage_backfill._doc_candidates(path, tmp_path / "data") == []


def test_a_second_field_source_never_cites_a_value_to_another_page(tmp_path, monkeypatch):
    # adversarial review 2026-11-29: field A reads page P; field B lists [Q, P]. Fetching Q for B would re-point the
    # run's url at Q and cite A's value to a page it was never read from. Once a page is read, later fields read it.
    from vendor_extractors import FieldSource
    P, Q = "https://example.test/p", "https://example.test/q"
    monkeypatch.setitem(board_backfill.FIELD_SOURCES, "adafruit", {
        "download_mode": FieldSource("a", lambda fm: [P], lambda text: {"mode": "auto"} if "auto" in text else None),
        "usb_serial": FieldSource("b", lambda fm: [Q, P], lambda text: "native" if "native" in text else None),
    })
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-funhouse\ntype: board\nbrand: adafruit\nsoc: esp32-s2\n---\n\nbody\n")
    path = _board(tmp_path, src, "adafruit-funhouse")
    asked = []
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({P: "auto", Q: "native"}, asked), TODAY,
                                          write=False, fields=("download_mode", "usb_serial"))
    assert entry["url"] == P and entry["citations"] == {"download_mode": P}
    assert Q not in asked
