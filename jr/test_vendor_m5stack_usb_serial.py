"""The m5stack × usb_serial resolver (demand work resolver-4159ba53d429e79a2ec02bf0).

m5stack's docs pages name the board's USB bridge in one place: the "USB Driver" section of their "Softwares" part
(`<h3 id="usb-driver" …>USB Driver</h3>`), which says which vendor driver to install ("manually installing the FTDI VCP
driver": Atom-Lite, StickC, StickC-Plus; "CP34X drivers (for CH9102)": StickC-Plus2). The shared extractor
(board_backfill.extract_usb_serial) misses the FTDI pages: it takes FTDI only as a part number ("FT232"). The extractor
reads that one section and returns the enum value of the one driver family it names; a section naming two (the Basic's
"Two driver-chip versions are available: CP210X (for CP2104) and CP34X (for CH9102)"), a family with no enum value, or a
page that names another bridge outside the section (StickC-Plus2's comparison table names StickC-Plus's CH552) grounds
nothing (cite-or-omit). The backfill runs it on the vendor doc page when the shared extractor omits the field, so the
value is corroborated and cited like any vendor value. Fixtures: jr/fixtures/doc_resolvers/m5stack/ (SOURCES.md)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

import board_backfill
from vendor_extractors import VENDOR_DOC_EXTRACTORS, m5stack

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "m5stack"
TODAY = "2026-12-20"
URLS = {
    "m5atom-lite": "https://docs.m5stack.com/en/core/ATOM%20Lite",
    "m5stick-c": "https://docs.m5stack.com/en/core/m5stickc",
    "m5stick-cplus": "https://docs.m5stack.com/en/core/m5stickc_plus",
    "m5stack-core": "https://docs.m5stack.com/en/core/basic",
}
# each page's USB Driver section names the FTDI driver ("install the FTDI driver"): FTDI is the enum's "other"
FTDI_BOARDS = ("m5atom-lite", "m5stick-c", "m5stick-cplus")


def _raw(name: str) -> str:
    return (FIX / f"{name}.html").read_text(encoding="utf-8")


# ─── the extractor ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id", FTDI_BOARDS)
def test_the_ftdi_driver_section_states_an_ftdi_bridge(board_id):
    assert m5stack.extract_usb_serial(_raw(board_id)) == "other"


@pytest.mark.parametrize("board_id", ["m5stack-core", "m5atoms3", "m5stick-cplus2"])
def test_a_page_without_one_stated_bridge_grounds_nothing(board_id):
    # Basic: two driver-chip versions; AtomS3: no USB Driver section; StickC-Plus2: another product's CH552 on the page
    assert m5stack.extract_usb_serial(_raw(board_id)) is None


def test_the_shared_extractor_misses_the_ftdi_pages():
    # the gap this resolver closes
    for board_id in FTDI_BOARDS:
        assert board_backfill.extract_usb_serial(board_backfill._visible_text(_raw(board_id))) is None


SECTION = '<h3 id="usb-driver" data-id="USB Driver">USB Driver</h3> <p>{}</p><h3 id="others">Others</h3>'


@pytest.mark.parametrize("statement, value", [
    ("The package contains CP34X drivers (for <strong>CH9102</strong>).", "ch9102"),
    ("Install the CH340 driver for your operating system.", "ch340"),
    ("Install the CH343 driver for your operating system.", "ch343"),
    ("Install the CP2102N driver for your operating system.", "cp2102n"),
    ("Install the CP2102 driver for your operating system.", "cp2102"),
    ("You can resolve this issue by manually installing the FTDI VCP driver.", "other"),
])
def test_the_one_driver_family_named_maps_to_its_enum_value(statement, value):
    assert m5stack.extract_usb_serial(SECTION.format(statement)) == value


@pytest.mark.parametrize("raw", [
    "",
    "<p>You can resolve this issue by manually installing the FTDI VCP driver.</p>",   # no USB Driver section
    SECTION.format("Click the links below to download the driver."),                  # names no driver family
    SECTION.format("Two driver-chip versions: CP210X (for CP2104) and CP34X (for CH9102)."),  # two families
    SECTION.format("Install the CP210X driver (for CP2104)."),                         # CP2104: no enum value
    SECTION.format("Install the CH552 driver."),                                       # CH552: no enum value
    SECTION.format("Install the FTDI driver.") + SECTION.format("Install the CH9102 driver."),  # two sections
    # another bridge named elsewhere on the page: the section may not be the board's
    "<table><tr><td>USB-UART Chip</td><td>CH552</td></tr></table>" + SECTION.format("Install the FTDI driver."),
    "<p>USB Chip CH9102</p>" + SECTION.format("Install the FTDI driver."),
])
def test_anything_but_one_driver_family_in_one_section_is_omitted(raw):
    assert m5stack.extract_usb_serial(raw) is None


def test_a_part_that_is_not_a_bridge_does_not_contest_the_section():
    # the Core2's touch controller FT6336U is an FTDI-like part number, not a USB bridge
    raw = "<p>Capacitive Touch IC FT6336U</p>" + SECTION.format("Install the FTDI VCP driver.")
    assert m5stack.extract_usb_serial(raw) == "other"


def test_the_extractor_is_registered_for_m5stack_usb_serial():
    assert VENDOR_DOC_EXTRACTORS["m5stack"]["usb_serial"] is m5stack.extract_usb_serial


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, board_id: str) -> Path:
    path = tmp_path / "data" / "boards" / "m5stack" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(REPO / "data" / "boards" / "m5stack" / board_id / "board.md", path)
    _without(path, "usb_serial")    # the backfill fills it on the real board: the copy is the board before that
    return path


def _without(path: Path, field: str) -> None:
    """The board as it was before `field` was grounded: the field and its `sources[]` rows removed, the rest kept."""
    fm, body = board_backfill.parse_frontmatter(path)
    fm.pop(field, None)
    fm["sources"] = [s for s in fm.get("sources") or [] if s.get("field") != field]
    front = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False, allow_unicode=True).strip()
    path.write_text(f"---\n{front}\n---\n\n{(body or '').strip()}\n", encoding="utf-8")


def test_the_board_a_test_copies_lacks_the_field_even_once_the_catalog_holds_it(tmp_path, monkeypatch):
    # the backfill PR itself fills the field on the real board: a copy that still holds it fails that very PR's tests
    board_id = FTDI_BOARDS[0]
    filled = tmp_path / "repo" / "data" / "boards" / "m5stack" / board_id / "board.md"
    filled.parent.mkdir(parents=True)
    fm, body = board_backfill.parse_frontmatter(REPO / "data" / "boards" / "m5stack" / board_id / "board.md")
    fm["usb_serial"] = "other"
    fm["sources"] = [*(fm.get("sources") or []), {"field": "usb_serial", "url": "https://example.invalid/", "verified": TODAY}]
    front = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False, allow_unicode=True).strip()
    filled.write_text(f"---\n{front}\n---\n\n{(body or '').strip()}\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "REPO", tmp_path / "repo")
    copied, _ = board_backfill.parse_frontmatter(_board(tmp_path / "copy", board_id))
    assert "usb_serial" not in copied
    assert [s for s in copied.get("sources") or [] if s.get("field") == "usb_serial"] == []


def _fetch(pages: dict):
    def fetch(url):
        return {"ok": True, "status": 200, "text": pages[url]} if url in pages else \
               {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


@pytest.mark.parametrize("board_id", FTDI_BOARDS)
def test_backfill_writes_usb_serial_cited_to_the_docs_page(tmp_path, board_id):
    path = _board(tmp_path, board_id)
    url = URLS[board_id]
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw(board_id)}), TODAY)
    assert "usb_serial" in entry["written"]
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["usb_serial"] == "other"
    assert [s for s in fm["sources"] if s["field"] == "usb_serial"] == [
        {"field": "usb_serial", "url": url, "verified": TODAY}]


def test_backfill_writes_no_usb_serial_from_a_page_naming_two_chips(tmp_path):
    path = _board(tmp_path, "m5stack-core")
    url = URLS["m5stack-core"]
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw("m5stack-core")}), TODAY,
                                          write=False)
    assert "usb_serial" not in (entry.get("written") or [])


def test_a_toolchain_conflict_still_withholds_the_vendor_value(tmp_path, monkeypatch):
    # the value comes from the vendor doc page, so the G3 corroboration still judges it
    path = _board(tmp_path, "m5stick-c")
    url = URLS["m5stick-c"]
    monkeypatch.setattr(board_backfill.board_corroboration, "consult",
                        lambda *a, **k: {"manifest": {"url": "https://example.invalid/m.json",
                                                      "values": {"usb_serial": "ch9102"}, "reasons": {}}})
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw("m5stick-c")}), TODAY,
                                          write=False)
    assert "usb_serial" not in (entry.get("written") or [])
    assert entry["needs_review"] == ["usb_serial"]
