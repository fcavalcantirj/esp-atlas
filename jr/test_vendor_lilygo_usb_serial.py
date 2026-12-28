"""The lilygo × usb_serial resolver (demand work resolver-35658ca5d89364a53770f01a).

lilygo's store page (the vendor doc page) cannot ground usb_serial: its site-wide nav names "Driver of CH9102" on every
product (VENDOR_UNGROUNDABLE_FIELDS). The board's page on LILYGO's documentation site (`wiki.lilygo.cc`, the
download_mode field source) states how its USB port works in one place: the Arduino IDE settings table of its Quick
Start (`<th>Arduino IDE Setting</th><th>Value</th>`), whose "USB Mode" row is the ESP32-S3's USB-Serial-JTAG peripheral
("Hardware CDC and JTAG": T-Deck, T-Dongle-S3, T5 E-Paper S3 Pro; "CDC and JTAG": T-Display-S3-AMOLED, T-Embed) and
whose "USB CDC On Boot" row is "Enable"/"Enabled" (the serial console is that port). The extractor returns
native-usb-serial-jtag only from such a table, on a page that names no USB bridge chip; a USB Mode row that is not that
peripheral (T-Watch-S3's "UART0/Hardware CDC", the Upload Mode's value), a board row naming a chip without it (T-Beam,
T-Display: "ESP32 Dev Module"), two settings tables or a bridge chip named anywhere ground nothing (cite-or-omit). It is
a field source, so the backfill reads it after the store page, and the toolchain corroboration (G3) still judges its
value. Fixtures: jr/fixtures/doc_resolvers/lilygo/ (SOURCES.md)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import board_backfill
from vendor_extractors import FIELD_SOURCES, lilygo

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "lilygo"
TODAY = "2026-12-28"
DATA = REPO / "data"   # read only: the T5's soc resolves through its module record
NATIVE = "native-usb-serial-jtag"
# each wiki page's settings table: USB Mode "(Hardware) CDC and JTAG", USB CDC On Boot "Enable(d)", an ESP32S3 board
NATIVE_BOARDS = ("lilygo-t-deck", "lilygo-t-dongle-s3", "lilygo-t5-epaper-s3-pro", "lilygo-t-display-s3-amoled",
                 "lilygo-t-embed")
# the two catalogued boards whose usb_serial a person authored from the schematics: the extractor agrees with both
AUTHORED_NATIVE = ("lilygo-t-beam-supreme", "lilygo-t-display-s3")


def _raw(board_id: str) -> str:
    return (FIX / f"{board_id}.wiki.html").read_text(encoding="utf-8")


def _url(board_id: str) -> str:
    return f"{lilygo.WIKI_BASE}/{lilygo.WIKI_PATHS[board_id]}/"


# ─── the extractor ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id", NATIVE_BOARDS)
def test_the_settings_table_states_the_native_usb_serial_jtag_port(board_id):
    assert lilygo.extract_usb_serial(_raw(board_id), _url(board_id)) == NATIVE


@pytest.mark.parametrize("board_id", AUTHORED_NATIVE)
def test_the_extractor_agrees_with_the_authored_records(board_id):
    fm, _ = board_backfill.parse_frontmatter(REPO / "data" / "boards" / "lilygo" / board_id / "board.md")
    assert lilygo.extract_usb_serial(_raw(board_id), _url(board_id)) == fm["usb_serial"] == NATIVE


@pytest.mark.parametrize("board_id", ["lilygo-t-watch-s3", "lilygo-t-beam", "lilygo-t-display"])
def test_a_page_whose_table_does_not_state_the_port_grounds_nothing(board_id):
    # T-Watch-S3: USB Mode "UART0/Hardware CDC" (the Upload Mode's value); T-Beam, T-Display: an ESP32 Dev Module
    assert lilygo.extract_usb_serial(_raw(board_id), _url(board_id)) is None


def test_the_shared_extractor_misses_the_wiki_pages():
    # the gap this resolver closes
    for board_id in NATIVE_BOARDS:
        assert board_backfill.extract_usb_serial(board_backfill._visible_text(_raw(board_id))) is None


HEAD = "<table><thead><tr><th>Arduino IDE Setting</th><th>Value</th></tr></thead><tbody>"
ROW = "<tr><td>{}</td><td><strong>{}</strong></td></tr>"


def _table(board="ESP32S3 Dev Module", usb_mode="Hardware CDC and JTAG", cdc="Enable") -> str:
    rows = [("Board", board), ("USB CDC On Boot", cdc), ("USB Mode", usb_mode), ("Upload Mode", "UART0/Hardware CDC")]
    return HEAD + "".join(ROW.format(k, v) for k, v in rows if v is not None) + "</tbody></table>"


@pytest.mark.parametrize("raw", [
    _table(),
    _table(usb_mode="CDC and JTAG", cdc="Enabled"),
    _table(board="ESP32-S3-USB-OTG"),
    # a note beside the table about other examples does not contest the table's own row
    _table() + "<p>Note: For examples with USB in the name, set USB Mode to USB-OTG (TinyUSB).</p>",
])
def test_a_table_stating_the_peripheral_grounds_native(raw):
    assert lilygo.extract_usb_serial(raw, "https://wiki.lilygo.cc/products/x/y/") == NATIVE


@pytest.mark.parametrize("raw", [
    "",
    "<p>USB Mode: Hardware CDC and JTAG. USB CDC On Boot: Enable.</p>",            # no settings table
    _table(usb_mode="UART0/Hardware CDC"),                                         # not the peripheral
    _table(usb_mode="USB-OTG (TinyUSB)"),                                          # the OTG stack, not serial-jtag
    _table(usb_mode=None),                                                         # no USB Mode row
    _table(cdc="Disable"),                                                         # the console is not that port
    _table(cdc=None),                                                              # no USB CDC On Boot row
    _table(board="ESP32 Dev Module"),                                              # a chip without the peripheral
    _table(board="ESP32S2 Dev Module"),                                            # S2: OTG only (no serial-jtag)
    _table(board=None),                                                            # no Board row
    _table() + _table(),                                                           # two settings tables
    _table() + "<p>The USB port is wired to a CH9102 USB-to-UART chip.</p>",       # a bridge chip named on the page
    _table() + "<p>Install the CP210x driver.</p>",
    "<p>USB to UART converter on board.</p>" + _table(),
    _table() + "<p>USB-UART chip: CH341.</p>",                                     # other bridge parts and wordings
    _table() + "<p>The PL2303 serial adapter.</p>",
    _table() + "<p>An FT231X on the USB port.</p>",
    _table() + "<p>USB-Serial converter.</p>",
    _table() + "<p>A UART bridge to the USB-C port.</p>",
    _table() + "<p>Onboard USB to serial/JTAG converter.</p>",                    # a bridge that also does JTAG
    _table() + "<p>A USB-to-UART/JTAG adapter.</p>",
    _table(board="ESP32C3 Dev Module"),                                            # no USB Mode menu: a pasted table
    _table(board="ESP32C6 Dev Module"),
    _table(board="ESP32 Dev Module / ESP32S3 Dev Module"),                         # a cell naming two chips
    # a th-keyed row contradicting the td-keyed one: two USB Mode rows
    _table().replace("</tbody>", "<tr><th>USB Mode</th><td>USB-OTG (TinyUSB)</td></tr></tbody>"),
])
def test_anything_but_one_table_stating_the_peripheral_is_omitted(raw):
    assert lilygo.extract_usb_serial(raw, "https://wiki.lilygo.cc/products/x/y/") is None


def test_a_th_keyed_table_is_read_like_a_td_keyed_one():
    raw = _table().replace("<tr><td>", "<tr><th>").replace("</td><td>", "</th><td>")
    assert lilygo.extract_usb_serial(raw, "https://wiki.lilygo.cc/products/x/y/") == NATIVE


def test_the_native_peripheral_by_name_does_not_read_as_a_bridge():
    raw = _table() + "<p>The USB-Serial-JTAG port of the ESP32-S3.</p>"
    assert lilygo.extract_usb_serial(raw, "https://wiki.lilygo.cc/products/x/y/") == NATIVE


def test_site_chrome_naming_a_driver_does_not_contest_the_table():
    # the store's nav "Driver of CH9102" trap: chrome is never a statement about the product
    raw = "<header><nav><a>Driver of CH9102</a></nav></header>" + _table()
    assert lilygo.extract_usb_serial(raw, "https://wiki.lilygo.cc/products/x/y/") == NATIVE


def test_the_extractor_is_the_lilygo_usb_serial_field_source():
    src = FIELD_SOURCES["lilygo"]["usb_serial"]
    assert src.extract is lilygo.extract_usb_serial and src.html
    assert src.candidates is lilygo.wiki_page_candidates


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, board_id: str) -> Path:
    path = tmp_path / "data" / "boards" / "lilygo" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(REPO / "data" / "boards" / "lilygo" / board_id / "board.md", path)
    return path


def _fetch(pages: dict):
    def fetch(url):
        return {"ok": True, "status": 200, "text": pages[url]} if url in pages else \
               {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


def _no_toolchain(monkeypatch, values=None):
    res = {"url": "https://example.invalid/m.json", "values": values or {}, "reasons": {}}
    monkeypatch.setattr(board_backfill.board_corroboration, "consult", lambda *a, **k: {"manifest": res})


@pytest.mark.parametrize("board_id", NATIVE_BOARDS)
def test_backfill_writes_usb_serial_cited_to_the_wiki_page(tmp_path, monkeypatch, board_id):
    _no_toolchain(monkeypatch)
    path = _board(tmp_path, board_id)
    url = _url(board_id)
    entry = board_backfill.backfill_board(path, DATA, _fetch({url: _raw(board_id)}), TODAY)
    assert "usb_serial" in entry["written"]
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["usb_serial"] == NATIVE
    assert [s for s in fm["sources"] if s["field"] == "usb_serial"] == [
        {"field": "usb_serial", "url": url, "verified": TODAY}]


def test_backfill_writes_no_usb_serial_from_the_watch_page(tmp_path, monkeypatch):
    _no_toolchain(monkeypatch)
    path = _board(tmp_path, "lilygo-t-watch-s3")
    url = _url("lilygo-t-watch-s3")
    entry = board_backfill.backfill_board(path, DATA, _fetch({url: _raw("lilygo-t-watch-s3")}), TODAY,
                                          write=False)
    assert "usb_serial" not in (entry.get("written") or [])


def test_a_toolchain_conflict_withholds_the_field_sourced_value(tmp_path, monkeypatch):
    # the value comes from a field source, read after the store page: the G3 corroboration still judges it
    _no_toolchain(monkeypatch, {"usb_serial": "ch340"})
    path = _board(tmp_path, "lilygo-t-deck")
    url = _url("lilygo-t-deck")
    entry = board_backfill.backfill_board(path, DATA, _fetch({url: _raw("lilygo-t-deck")}), TODAY,
                                          write=False)
    assert "usb_serial" not in (entry.get("values") or {})
    assert entry["needs_review"] == ["usb_serial"]
    assert entry["corroboration"]["usb_serial"]["board_value"] == NATIVE


def test_a_withheld_value_does_not_hold_another_field_sources_page(tmp_path, monkeypatch):
    # the photo's product page is read the same run: a withheld usb_serial must not keep it waiting forever
    _no_toolchain(monkeypatch, {"usb_serial": "ch340"})
    path = _board(tmp_path, "lilygo-t-deck")
    fm, _ = board_backfill.parse_frontmatter(path)
    store = lilygo.product_page_candidates(fm)
    assert store
    pages = {_url("lilygo-t-deck"): _raw("lilygo-t-deck"),
             store[0]: '<meta property="og:image:secure_url" content="https://lilygo.cc/cdn/shop/files/t-deck.jpg">'}
    monkeypatch.setattr(board_backfill, "_missing_fields", lambda fm, brand=None: ["usb_serial", "images"])
    entry = board_backfill.backfill_board(path, DATA, _fetch(pages), TODAY, write=False)
    assert entry["needs_review"] == ["usb_serial"]
    assert list(entry["values"]) == ["images"]
    assert entry["values"]["images"]["photo"] == "https://lilygo.cc/cdn/shop/files/t-deck.jpg"
    assert entry["field_reasons"]["usb_serial"]["wiki_page"] == board_backfill.board_corroboration.NEEDS_REVIEW


def test_a_withheld_value_keeps_the_page_it_came_from_as_the_entry_url(tmp_path, monkeypatch):
    # the store page is unreachable and usb_serial is the only field-source field: the entry names the wiki page read
    _no_toolchain(monkeypatch, {"usb_serial": "ch340"})
    path = _board(tmp_path, "lilygo-t-deck")
    monkeypatch.setattr(board_backfill, "_missing_fields", lambda fm, brand=None: ["usb_serial"])
    entry = board_backfill.backfill_board(path, DATA, _fetch({_url("lilygo-t-deck"): _raw("lilygo-t-deck")}), TODAY,
                                          write=False)
    assert entry["reason"] == "needs-review" and entry["needs_review"] == ["usb_serial"]
    assert entry["url"] == _url("lilygo-t-deck")


def test_an_agreeing_toolchain_corroborates_the_field_sourced_value(tmp_path, monkeypatch):
    _no_toolchain(monkeypatch, {"usb_serial": NATIVE})
    path = _board(tmp_path, "lilygo-t-deck")
    url = _url("lilygo-t-deck")
    entry = board_backfill.backfill_board(path, DATA, _fetch({url: _raw("lilygo-t-deck")}), TODAY,
                                          write=False)
    assert entry["values"]["usb_serial"] == NATIVE
    assert entry["corroboration"]["usb_serial"]["verdict"] == board_backfill.board_corroboration.CORROBORATED
