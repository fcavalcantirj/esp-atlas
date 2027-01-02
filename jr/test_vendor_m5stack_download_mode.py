"""The m5stack × download_mode resolver (demand work resolver-bd89e838b9e40c067108c5df).

m5stack's docs pages state how to enter download mode in one section of their "Learn" part, never in one sentence the
shared extractor (board_backfill.extract_download_mode) can take: its first sentence runs on from the flattened spec
table ("... Gross Weight 11.2g Learn Download Mode Connect the device ..."), over the shared extractor's length guard,
and its last one only states the result ("... the device has entered download mode."). The section is either a tip box
(`<div class="tip-title">Download Mode</div> <div class="tip-content">…</div>`: AtomS3, AtomS3 Lite) or a heading
(`<h3 id="download-mode" …>Download Mode</h3> <p>…</p>`: Cardputer, NanoC6). The extractor quotes that one section
whole, as the page writes it, and nothing else (cite-or-omit); the backfill reads the docs page the board record cites.
Fixtures: jr/fixtures/doc_resolvers/m5stack/ (pages as served, SOURCES.md).

The UiFlow2 guide (demand work resolver-0f6c35d9ecc08abc3cfa897e, 2027-01-02): a docs page with no Download Mode section
(Basic, Core2, Fire, Atom-Lite, the Sticks) names its own "<Product> UiFlow2 Quick Start" guide, and that guide's
flashing step states how the device enters download mode ("Connect the device to the computer with a USB cable. After
the device powers on, plug in the USB port to enter download mode."; Atom-Lite: "... will automatically enter download
mode."). The backfill reads the docs page the board cites, then the guide it names; the guide is the page cited."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

import board_backfill
from vendor_extractors import FIELD_SOURCES, m5stack

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "m5stack"
TODAY = "2026-12-16"
CARDPUTER = "https://docs.m5stack.com/en/core/Cardputer"
NANOC6 = "https://docs.m5stack.com/en/core/M5NanoC6"
# copied from the pages: the section's text, its final period dropped (the `steps` convention)
ATOMS3_STEPS = ("Connect the device to a computer via a USB Type-C data cable. Press and hold the reset button until the "
                "internal green LED lights up, then release it. The green LED turns off, indicating that the device has "
                "entered download mode")
STEPS = {
    "m5atoms3": ATOMS3_STEPS,
    "m5atoms3-lite": ATOMS3_STEPS,
    "m5cardputer": ("Set the side power switch on the Cardputer to the OFF position. Before powering on, press and hold "
                    "the G0 button while connecting the device to a computer via a USB Type-C data cable. Release the "
                    "button after the device is powered on; the device enters download mode"),
    "m5nanoc6": ("Press and hold the button on the front of the device, connect the device to a computer via a USB "
                 "Type-C data cable, then release the button after the device is powered on. The device enters "
                 "download mode"),
}


def _raw(name: str) -> str:
    return (FIX / f"{name}.html").read_text(encoding="utf-8")


# ─── the extractor ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id", sorted(STEPS))
def test_the_download_mode_section_is_quoted_whole_as_written(board_id):
    url = f"https://docs.m5stack.com/en/core/{board_id}"
    assert m5stack.extract_download_mode(_raw(board_id), url) == {"mode": "manual", "steps": STEPS[board_id]}


def test_a_page_without_a_download_mode_section_grounds_nothing():
    # M5StickC PLUS2: its page never states how to enter download mode
    assert m5stack.extract_download_mode(_raw("m5stick-cplus2"), "https://docs.m5stack.com/en/core/M5StickC%20PLUS2") is None


def test_the_shared_extractor_misses_these_pages():
    # the gap this resolver closes: the shared sentence extractor grounds none of them
    for board_id in STEPS:
        assert board_backfill.extract_download_mode(board_backfill._visible_text(_raw(board_id))) is None


TIP = '<div class="tip"><div class="tip-title">Download Mode</div> <div class="tip-content">{}</div></div>'
HEAD = '<h3 id="download-mode" data-id="Download Mode">Download Mode</h3> <p>{}</p><h3 id="next">Next</h3>'
GOOD = "Press and hold the reset button until the green LED lights up, then release it. The device enters download mode."


@pytest.mark.parametrize("raw", [
    "",
    f"<p>{GOOD}</p>",                                                     # no Download Mode section: whose steps?
    TIP.format("The device enters download mode automatically."),       # no action to take: not a manual instruction
    TIP.format("Release the button; the device enters download mode."),  # releases a button it never held
    TIP.format("Press and hold the reset button until the green LED lights up."),  # never says it is download mode
    TIP.format("<div>Press and hold the reset button.</div> The device enters download mode."),  # nested block: cut
    HEAD.format(""),                                                      # an empty section
    TIP.format(GOOD) + HEAD.format(GOOD.replace("reset", "G0")),          # two different instructions: ambiguous
    '<div class="tip-title">UiFlow Download Mode</div> <div class="tip-content">' + GOOD + "</div>",  # another mode
    TIP.format("Connect the device via USB-C; it enters download mode automatically."),  # automatic: not manual
    TIP.format("Press the reset button to exit download mode."),        # leaving the mode is not entering it
    # a tip inside the heading's section is part of it: a quote that stopped before it would cut its precondition
    '<h3 id="download-mode">Download Mode</h3> <p>' + GOOD + '</p><div class="tip"><div class="tip-title">Note'
    '</div> <div class="tip-content">Set the power switch to OFF first.</div></div><h3 id="next">Next</h3>',
    # a section the extractor cannot read whole (it holds a block) next to one it can: never pick the other
    TIP.format(GOOD) + '<h3 id="download-mode">Download Mode</h3> <div><table><tr><td>V1.1</td></tr></table></div>',
])
def test_anything_but_one_stated_download_mode_section_is_omitted(raw):
    assert m5stack.extract_download_mode(raw, CARDPUTER) is None


def test_inline_tags_are_text_as_the_page_shows_it():
    raw = TIP.format("Press and hold the <code>G0</code> button while connecting the <b>re</b>set cable. "
                     "The device enters download mode on <code>G0</code>.")
    assert m5stack.extract_download_mode(raw, CARDPUTER)["steps"] == (
        "Press and hold the G0 button while connecting the reset cable. The device enters download mode on G0")


def test_the_same_section_stated_twice_is_one_statement():
    assert m5stack.extract_download_mode(TIP.format(GOOD) + HEAD.format(GOOD), CARDPUTER) == {
        "mode": "manual", "steps": GOOD.rstrip(".")}


# ─── the page: the docs page the board cites ──────────────────────────────────────────────────────

def test_the_page_is_the_docs_page_the_board_cites_for_the_record_or_its_download_mode():
    assert m5stack.download_mode_page_candidates({"sources": [{"field": "*", "url": CARDPUTER}]}) == [CARDPUTER]
    assert m5stack.download_mode_page_candidates({"sources": [{"field": "download_mode", "url": NANOC6}]}) == [NANOC6]


def test_no_page_several_pages_or_a_page_cited_for_another_field_name_no_page():
    assert m5stack.download_mode_page_candidates({}) == []
    assert m5stack.download_mode_page_candidates({"sources": [{"field": "*", "url": "https://shop.m5stack.com/x"}]}) == []
    two = {"sources": [{"field": "*", "url": CARDPUTER}, {"field": "*", "url": NANOC6}]}
    assert m5stack.download_mode_page_candidates(two) == []
    other = {"sources": [{"field": "display", "url": NANOC6}]}   # a page cited for one other field may be a module's
    assert m5stack.download_mode_page_candidates(other) == []


def test_the_field_source_is_registered_for_m5stack():
    src = FIELD_SOURCES["m5stack"]["download_mode"]
    assert src.html and src.extract is m5stack.extract_download_mode
    assert src.candidates is m5stack.download_mode_page_candidates


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, board_id: str) -> Path:
    path = tmp_path / "data" / "boards" / "m5stack" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(REPO / "data" / "boards" / "m5stack" / board_id / "board.md", path)
    _without(path, "download_mode")    # the backfill fills it on the real board: the copy is the board before that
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
    board_id = sorted(STEPS)[0]
    filled = tmp_path / "repo" / "data" / "boards" / "m5stack" / board_id / "board.md"
    filled.parent.mkdir(parents=True)
    fm, body = board_backfill.parse_frontmatter(REPO / "data" / "boards" / "m5stack" / board_id / "board.md")
    fm["download_mode"] = {"mode": "manual", "steps": "x"}
    fm["sources"] = [*(fm.get("sources") or []), {"field": "download_mode", "url": "https://example.invalid/", "verified": TODAY}]
    front = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False, allow_unicode=True).strip()
    filled.write_text(f"---\n{front}\n---\n\n{(body or '').strip()}\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "REPO", tmp_path / "repo")
    copied, _ = board_backfill.parse_frontmatter(_board(tmp_path / "copy", board_id))
    assert "download_mode" not in copied
    assert [s for s in copied.get("sources") or [] if s.get("field") == "download_mode"] == []


def _fetch(pages: dict):
    def fetch(url):
        return {"ok": True, "status": 200, "text": pages[url]} if url in pages else \
               {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


@pytest.mark.parametrize("board_id, url", [
    ("m5cardputer", CARDPUTER), ("m5nanoc6", NANOC6),
    ("m5atoms3", "https://docs.m5stack.com/en/core/AtomS3"),             # no usb_serial: the vendor pass grounds none
    ("m5atoms3-lite", "https://docs.m5stack.com/en/core/AtomS3%20Lite"),
])
def test_backfill_writes_download_mode_cited_to_the_docs_page(tmp_path, board_id, url):
    path = _board(tmp_path, board_id)
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw(board_id)}), TODAY)
    assert "download_mode" in entry["written"]
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["download_mode"] == {"mode": "manual", "steps": STEPS[board_id]}
    cited = [s for s in fm["sources"] if s["field"] == "download_mode"]
    assert cited == [{"field": "download_mode", "url": url, "verified": TODAY}]


def test_backfill_writes_nothing_for_download_mode_from_a_page_that_states_none(tmp_path):
    path = _board(tmp_path, "m5stick-cplus2")
    url = "https://docs.m5stack.com/en/core/M5StickC%20PLUS2"
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw("m5stick-cplus2")}), TODAY,
                                          write=False)
    assert "download_mode" not in (entry.get("written") or [])


# ─── the UiFlow2 guide the docs page names (demand work resolver-0f6c35d9ecc08abc3cfa897e) ────────────────────────

GUIDE = "https://docs.m5stack.com/en/uiflow2/{}/program"
PLUG_STEPS = ("Connect the device to the computer with a USB cable. After the device powers on, plug in the USB port to "
              "enter download mode")
# board -> (the docs page it cites, the guide that page names, its fixture, what the guide states)
GUIDES = {
    "m5stack-core": ("https://docs.m5stack.com/en/core/basic", GUIDE.format("m5core"), "m5stack-core",
                     {"mode": "manual", "steps": PLUG_STEPS}),
    "m5stack-core2": ("https://docs.m5stack.com/en/core/core2", GUIDE.format("m5core2"), "m5stack-core2",
                      {"mode": "manual", "steps": PLUG_STEPS}),
    # its docs page names the Core2 guide as "Core2 for AWS UiFlow2 Quick Start": the maker's own word that it is its guide
    "m5stack-core-aws": ("https://docs.m5stack.com/en/core/core2_for_aws", GUIDE.format("m5core2"), "m5stack-core2",
                         {"mode": "manual", "steps": PLUG_STEPS}),
    "m5stack-fire": ("https://docs.m5stack.com/en/core/fire", GUIDE.format("m5fire"), "m5stack-fire",
                     {"mode": "manual", "steps": "Enter download mode: connect the device to the computer with a USB cable"}),
    "m5atom-lite": ("https://docs.m5stack.com/en/core/ATOM%20Lite", GUIDE.format("atomlite"), "m5atom-lite",
                    {"mode": "auto"}),
}


def _guide(name: str) -> str:
    return (FIX / f"{name}.uiflow2.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("board_id", sorted({v[2] for v in GUIDES.values()}))
def test_the_guide_states_how_the_device_enters_download_mode(board_id):
    _, guide, fixture, value = next(v for v in GUIDES.values() if v[2] == board_id)
    assert m5stack.extract_download_mode(_guide(fixture), guide) == value


def test_a_guide_whose_flashing_step_never_names_download_mode_grounds_nothing():
    assert m5stack.extract_download_mode(_guide("m5stick-c"), GUIDE.format("m5stickc")) is None


@pytest.mark.parametrize("board_id", sorted(GUIDES))
def test_the_docs_page_names_its_own_uiflow2_guide(board_id):
    docs, guide, _, _ = GUIDES[board_id]
    assert m5stack.located_download_mode_page(_raw(board_id), docs) == guide


def test_a_docs_page_with_its_own_download_mode_section_is_its_own_page():
    assert m5stack.located_download_mode_page(_raw("m5cardputer"), CARDPUTER) == CARDPUTER
    assert m5stack.located_download_mode_page(_raw("m5nanoc6"), NANOC6) == NANOC6


def test_a_docs_page_naming_no_uiflow2_guide_names_no_page():
    assert m5stack.located_download_mode_page(_raw("m5stamp-c3"), "https://docs.m5stack.com/en/core/Stamp_C3") is None


LINK = '<a target="_blank" href="/en/uiflow2/{}/program">{}</a>'


@pytest.mark.parametrize("raw", [
    "",
    "<h1>Basic</h1>" + LINK.format("m5core", "UiFlow2"),                                   # never named as its guide
    "<h1>Basic</h1>" + LINK.format("m5core", "Fire UiFlow2 Quick Start"),                  # another product's guide
    "<h1>Basic</h1>" + LINK.format("m5core", "Basic UiFlow2 Quick Start") + LINK.format("m5fire", "UiFlow2"),  # two
    "<h1>Basic</h1><h1>Fire</h1>" + LINK.format("m5core", "Basic UiFlow2 Quick Start"),     # whose page is it?
])
def test_a_docs_page_naming_no_one_guide_as_its_own_names_no_page(raw):
    assert m5stack.located_download_mode_page(raw, "https://docs.m5stack.com/en/core/basic") is None


def _guide_page(step: str, name: str = "Basic", firmware: str = "Basic") -> str:
    return (f'<h1 id="x">{name}: Flash Firmware &amp; Run Code</h1><h2 id="1">1. USB Driver</h2><p>Install it.</p>'
            f'<h2 id="2">2. Flash UiFlow2 Firmware</h2> <ol><li>Install M5Burner.</li> <li>Download the firmware for '
            f'<code>{firmware}</code> in M5Burner.</li></ol> <ol start="3"><li><p>{step}</p></li></ol>'
            f'<h2 id="3">3. Run Code</h2><p>Done.</p>')


PLUG = "Connect the device with a USB cable. After the device powers on, plug in the USB port to enter download mode."


def test_the_guide_step_is_quoted_from_its_start_through_the_download_mode_sentence():
    raw = _guide_page(PLUG + " When M5Burner displays <code>Found New Device</code>, the connection is successful.")
    assert m5stack.extract_download_mode(raw, GUIDE.format("m5core")) == {"mode": "manual", "steps": PLUG.rstrip(".")}


@pytest.mark.parametrize("raw", [
    _guide_page(PLUG, firmware="Fire"),                                      # the firmware of another product
    _guide_page(PLUG, name="Basic UiFlow2 Quick Start: Basic"),               # its title names no one product
    _guide_page(PLUG).replace("<h1", "<h1>Fire: Flash Firmware &amp; Run Code</h1><h1", 1),   # two titles
    _guide_page(PLUG) + '<h2 id="4">4. UiFlow2 Firmware Update</h2><ol><li>Press and hold G0 while connecting the cable '
                        "to enter download mode.</li></ol>",                 # two different statements
    _guide_page("The device does not enter download mode when you plug in the USB port."),   # negated
    _guide_page("Press the reset button to exit download mode."),           # leaving it is not entering it
    _guide_page("The device stays in download mode."),                      # no entry stated
    _guide_page("After the device powers on, it will enter download mode."),  # no action, not automatic: whose act?
    _guide_page(PLUG).replace("Flash UiFlow2 Firmware", "Run Code"),          # no flashing step
])
def test_anything_but_one_stated_entry_in_the_guides_flashing_step_is_omitted(raw):
    assert m5stack.extract_download_mode(raw, GUIDE.format("m5core")) is None


def test_the_guide_reading_applies_to_a_guide_url_only():
    # a docs page is read for its Download Mode section alone, as before
    assert m5stack.extract_download_mode(_guide_page(PLUG), "https://docs.m5stack.com/en/core/basic") is None


def test_the_field_source_locates_the_guide():
    assert FIELD_SOURCES["m5stack"]["download_mode"].locate is m5stack.located_download_mode_page


@pytest.mark.parametrize("board_id", sorted(GUIDES))
def test_backfill_writes_download_mode_cited_to_the_guide(tmp_path, board_id):
    docs, guide, fixture, value = GUIDES[board_id]
    path = _board(tmp_path, board_id)
    fetch = _fetch({docs: _raw(board_id), guide: _guide(fixture)})
    entry = board_backfill.backfill_board(path, tmp_path / "data", fetch, TODAY)
    assert "download_mode" in entry["written"]
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["download_mode"] == value
    assert [s for s in fm["sources"] if s["field"] == "download_mode"] == [
        {"field": "download_mode", "url": guide, "verified": TODAY}]


def test_backfill_writes_nothing_from_a_guide_that_states_no_download_mode(tmp_path):
    path = _board(tmp_path, "m5stick-c")
    docs = "https://docs.m5stack.com/en/core/m5stickc"
    fetch = _fetch({docs: _raw("m5stick-c"), GUIDE.format("m5stickc"): _guide("m5stick-c")})
    entry = board_backfill.backfill_board(path, tmp_path / "data", fetch, TODAY, write=False)
    assert "download_mode" not in (entry.get("written") or [])
