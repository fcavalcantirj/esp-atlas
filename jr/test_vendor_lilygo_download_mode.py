"""The lilygo × download_mode resolver (demand work resolver-4d1f466517db913ef570a8db).

LILYGO's store page (`lilygo.cc/products/<slug>`, the vendor doc page) never states how to enter download mode; the
board's page on LILYGO's documentation site (`wiki.lilygo.cc/products/<series>/<slug>/`) does, as one entry of its FAQ
section (`<h2 id="faq">`): `<li><p><strong>Q. Upload keeps failing?</strong><br> A. Hold the BOOT button while …</p>
</li>`. The extractor quotes that one answer whole, as the page writes it, and nothing else (cite-or-omit). A FAQ that
speaks of download mode or BOOT in another form is omitted: T-Display-S3 (a bold line over a bullet list: it cannot be
quoted whole), T-Beam, T-Watch-S3, T5 E-Paper S3 Pro (BOOT steps that never say they are download mode).
Fixtures: jr/fixtures/doc_resolvers/lilygo/ (pages as served, SOURCES.md)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

import board_backfill
from vendor_extractors import FIELD_SOURCES, lilygo

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "lilygo"
TODAY = "2026-12-24"
W = "https://wiki.lilygo.cc/products"
WIKI = {
    "lilygo-t-beam": f"{W}/t-beam-series/t-beam/",
    "lilygo-t-beam-supreme": f"{W}/t-beam-series/t-beam-supreme/",
    "lilygo-t-deck": f"{W}/t-deck-series/t-deck/",
    "lilygo-t-display": f"{W}/t-display-series/t-display/",
    "lilygo-t-display-s3": f"{W}/t-display-series/t-display-s3/",
    "lilygo-t-display-s3-amoled": f"{W}/t-display-series/t-display-s3-amoled/",
    "lilygo-t-dongle-s3": f"{W}/t-dongle-series/t-dongle-s3/",
    "lilygo-t-embed": f"{W}/t-embed-series/t-embed/",
    "lilygo-t-watch-s3": f"{W}/t-watch-series/t-watch-s3/",
    "lilygo-t5-epaper-s3-pro": f"{W}/t5-series/t5-e-paper-s3-pro/",
}
# copied from the pages: the FAQ answer's text, its final period dropped (the `steps` convention)
STEPS = {
    "lilygo-t-beam-supreme": ("Ensure USB CDC On Boot is enabled. Hold the BOOT button and click RESET to enter "
                              "download mode"),
    "lilygo-t-deck": ("Hold the trackball center button (BOOT), then insert USB, then click Upload. After completion, "
                      "press RST to exit download mode"),
    "lilygo-t-dongle-s3": ("Hold the BOOT button while plugging the T-Dongle-S3 into the computer USB port to enter "
                           "download mode. After flashing, unplug and power it again. Do not hold BOOT while "
                           "powering on for normal startup"),
}


def _raw(board_id: str) -> str:
    return (FIX / f"{board_id}.wiki.html").read_text(encoding="utf-8")


# ─── the extractor ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id", sorted(STEPS))
def test_the_faq_answer_is_quoted_whole_as_written(board_id):
    assert lilygo.extract_download_mode(_raw(board_id), WIKI[board_id]) == {"mode": "manual", "steps": STEPS[board_id]}


@pytest.mark.parametrize("board_id", sorted(set(WIKI) - set(STEPS)))
def test_every_other_mapped_page_grounds_nothing(board_id):
    # T-Display, T-Display-S3-AMOLED, T-Embed: their FAQ never speaks of it. T-Beam ("Hold the BOOT button, press and
    # release RST, then click Upload."), T-Watch-S3, T5: BOOT steps that never say they are download mode. T-Display-S3:
    # "Can't upload any sketch，Please enter the upload mode manually." over a bullet list, no Q./A. entry to quote whole
    assert lilygo.extract_download_mode(_raw(board_id), WIKI[board_id]) is None


def test_the_shared_extractor_misses_these_answers():
    # the gap this resolver closes: the shared sentence extractor reads the store page, which states nothing (T-Beam
    # Supreme's, as served to the photo resolver), and on a wiki page it would take one sentence at most, never the
    # whole answer (T-Beam Supreme's "Hold the BOOT button …" without its "Ensure USB CDC On Boot is enabled.")
    store = (REPO / "jr" / "fixtures" / "vendor_images" / "lilygo-t-beam-supreme.html").read_text(encoding="utf-8")
    assert board_backfill.extract_download_mode(board_backfill._visible_text(store)) is None
    for board_id in STEPS:
        shared = board_backfill.extract_download_mode(board_backfill._visible_text(_raw(board_id)))
        assert shared != {"mode": "manual", "steps": STEPS[board_id]}


FAQ = '<h2 id="faq" tabindex="-1">FAQ <a class="header-anchor" href="#faq">​</a></h2><ul>{}</ul>'
QA = "<li><p><strong>Q. {}</strong>{} A. {}</p></li>"
GOOD = "Hold the BOOT button and click RESET to enter download mode."
NEXT = '<h2 id="version-history" tabindex="-1">Version History</h2>'


def _faq(*entries: str) -> str:
    return FAQ.format("".join(entries))


@pytest.mark.parametrize("raw", [
    "",
    f"<p>{GOOD}</p>",                                                       # no FAQ section: whose answer?
    _faq(QA.format("Battery life is short?", "", "Enable deep sleep mode.")),  # the FAQ never names the mode
    _faq(QA.format("Cannot flash?", "", "The board enters download mode automatically.")),  # nothing to do
    _faq(QA.format("Cannot flash?", "", "Click RESET to enter download mode.")),  # no BOOT button held: not the entry
    _faq(QA.format("Cannot flash?", "", "Use the BOOT button.")),            # never says it is download mode
    _faq(QA.format("Cannot flash?", "", GOOD), QA.format("Still failing?", "", GOOD.replace("RESET", "RST"))),  # two
    _faq("<li><p><strong>Please enter the upload mode manually.</strong></p><ul><li>Press and hold the <strong>BOOT"
         "</strong> button</li></ul></li>"),                                 # a list: it cannot be quoted whole
    _faq(QA.format("Cannot flash?", "", GOOD), "<li><p>Or enter download mode with the trackball.</p></li>"),  # + other
    _faq(QA.format("Cannot flash?", "",
                   "<code>Hold</code> the BOOT button:</p><ul><li>then download mode</li></ul><p>")),
    # exit only
    _faq(QA.format("Board stuck after flashing?", "", "Press RST to exit download mode; do not hold BOOT.")),
    _faq(QA.format("Cannot flash?", "", "No need to press BOOT: the board enters download mode by itself.")),  # auto
    _faq(QA.format("Cannot flash?", "", "Set Upload Mode to UART0/Hardware CDC, then press Upload; the BOOT button is "
                   "not needed.")),                                          # the IDE's Upload Mode menu: no mode named
    # T-Beam's: BOOT steps that never say they are download mode
    _faq(QA.format("Cannot flash firmware?", "", "Hold the BOOT button, press and release RST, then click Upload.")),
    # an answer that runs on past its paragraph is never cut short
    _faq("<li><p><strong>Q. Upload fails?</strong> A. Hold BOOT and press RST to enter download mode, then:</p><ul><li>"
         "release BOOT</li></ul></li>"),
    _faq("<li><p><strong>Q. Upload fails?</strong> A. " + GOOD + "</p><p>On V1.1 boards use IO0.</p></li>"),
    _faq(QA.format("How to flash the ESP32-C3 keyboard MCU?", "", "Hold BOOT on the 6-pin header and press RST to "
                   "enter download mode.")),                                 # another chip's procedure
    _faq(QA.format("How do I enter download mode?", "", "See the Quick Start.")),  # the question speaks of it: no steps
    _faq(QA.format("Battery life is short?", "", GOOD)),                    # not a question about flashing the board
    _faq(QA.format("Board stuck in download mode after upload?", "", "Press RST to exit download mode; hold the BOOT "
                   "button only when you upload again.")),                   # the way out first: no entry
    _faq(QA.format("Board won't run after upload?", "", "It isn't necessary to press BOOT: the board enters download "
                   "mode on its own.")),
    _faq(QA.format("Board won't run after upload?", "", "Avoid pressing the BOOT button while powering on, or the "
                   "board enters download mode.")),
    _faq(QA.format("Board won't run after upload?", "", "Don&rsquo;t hold BOOT while powering on, or it stays in "
                   "download mode.")),                                       # a typographic apostrophe
    _faq(QA.format("Upload keeps failing?", "", "For the ESP32-C3 keyboard, hold its BOOT button and press RST to "
                   "enter download mode.")),                                       # another chip, named in the answer
    # a second procedure the FAQ states in other words: which one is the board's would be a guess
    _faq(QA.format("Cannot flash?", "", GOOD), QA.format("Still failing?", "", "Hold the Boot button and press RST.")),
    _faq(QA.format("Cannot flash?", "", GOOD), QA.format("Still failing?", "", "Connect IO0 to GND, then reset.")),
    _faq(QA.format("Cannot flash?", "", GOOD), QA.format("Still failing?", "", "Enter the bootloader with a button.")),
])
def test_anything_but_one_quotable_faq_answer_naming_download_mode_is_omitted(raw):
    assert lilygo.extract_download_mode(raw, WIKI["lilygo-t-deck"]) is None


def test_inline_tags_and_a_line_break_are_text_as_the_page_shows_it():
    raw = _faq(QA.format("Upload keeps failing?", "<br>", "Hold the <strong>BOOT</strong> button and click "
                         "<code>RESET</code> to enter download mode &amp; upload.")) + NEXT
    assert lilygo.extract_download_mode(raw, WIKI["lilygo-t-deck"]) == {
        "mode": "manual", "steps": "Hold the BOOT button and click RESET to enter download mode & upload"}


def test_only_the_faq_section_is_read():
    # an answer under the next heading is another section's: the page's FAQ states nothing about the mode
    raw = _faq(QA.format("Battery life is short?", "", "Enable deep sleep mode.")) + NEXT + \
        "<ul>" + QA.format("Cannot flash?", "", GOOD) + "</ul>"
    assert lilygo.extract_download_mode(raw, WIKI["lilygo-t-deck"]) is None


def test_the_same_answer_stated_twice_is_one_statement():
    raw = _faq(QA.format("Cannot flash?", "", GOOD), QA.format("Upload fails?", "<br>", GOOD))
    assert lilygo.extract_download_mode(raw, WIKI["lilygo-t-deck"]) == {"mode": "manual", "steps": GOOD.rstrip(".")}


# ─── the page: the board's own wiki page ──────────────────────────────────────────────────────────

def test_the_page_is_the_wiki_page_of_the_board():
    for board_id, url in WIKI.items():
        assert lilygo.wiki_page_candidates({"id": board_id}) == [url]


def test_boot_held_in_a_clause_that_negates_it_is_no_instruction():
    raw = _faq(QA.format("Upload fails?", "", "Do not hold BOOT; it enters download mode after RST."))
    assert lilygo.extract_download_mode(raw, WIKI["lilygo-t-deck"]) is None
    raw = _faq(QA.format("Upload fails?", "", "Hold the trackball center button (BOOT) to enter download mode. Do not "
                         "hold BOOT afterwards."))
    assert lilygo.extract_download_mode(raw, WIKI["lilygo-t-deck"])["steps"].startswith("Hold the trackball")


def test_a_board_the_wiki_has_no_page_for_names_no_page():
    # the wiki has no T-QT Pro page (404 on 2026-12-24); an unknown id is never guessed
    assert lilygo.wiki_page_candidates({"id": "lilygo-t-qt-pro"}) == []
    assert lilygo.wiki_page_candidates({"id": "lilygo-t-unknown"}) == []
    assert lilygo.wiki_page_candidates({}) == []


def test_the_field_source_is_registered_for_lilygo():
    src = FIELD_SOURCES["lilygo"]["download_mode"]
    assert src.html and src.extract is lilygo.extract_download_mode
    assert src.candidates is lilygo.wiki_page_candidates


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, board_id: str) -> Path:
    path = tmp_path / "data" / "boards" / "lilygo" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(REPO / "data" / "boards" / "lilygo" / board_id / "board.md", path)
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
    filled = tmp_path / "repo" / "data" / "boards" / "lilygo" / board_id / "board.md"
    filled.parent.mkdir(parents=True)
    fm, body = board_backfill.parse_frontmatter(REPO / "data" / "boards" / "lilygo" / board_id / "board.md")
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


@pytest.mark.parametrize("board_id", sorted(STEPS))
def test_backfill_writes_download_mode_cited_to_the_wiki_page(tmp_path, board_id):
    path = _board(tmp_path, board_id)
    url = WIKI[board_id]
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw(board_id)}), TODAY)
    assert "download_mode" in entry["written"]
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["download_mode"] == {"mode": "manual", "steps": STEPS[board_id]}
    cited = [s for s in fm["sources"] if s["field"] == "download_mode"]
    assert cited == [{"field": "download_mode", "url": url, "verified": TODAY}]


def test_backfill_writes_download_mode_in_one_run_with_the_store_page_served(tmp_path):
    # the production path with every page it could read served: T-Beam Supreme has no vendor doc (no store-page slug in
    # LILYGO_DOC_PATHS) and no gated field grounds before the field sources, so the wiki page is read in the same run
    path = _board(tmp_path, "lilygo-t-beam-supreme")
    store = (REPO / "jr" / "fixtures" / "vendor_images" / "lilygo-t-beam-supreme.html").read_text(encoding="utf-8")
    url = WIKI["lilygo-t-beam-supreme"]
    pages = {"https://lilygo.cc/products/t-beam-supreme": store, url: _raw("lilygo-t-beam-supreme")}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY)
    assert entry["written"] == ["download_mode"] and entry["url"] == url
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["download_mode"] == {"mode": "manual", "steps": STEPS["lilygo-t-beam-supreme"]}


@pytest.mark.parametrize("board_id", ["lilygo-t-beam", "lilygo-t-display-s3"])
def test_backfill_writes_nothing_for_download_mode_from_a_page_that_states_none(tmp_path, board_id):
    path = _board(tmp_path, board_id)
    url = WIKI[board_id]
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw(board_id)}), TODAY, write=False)
    assert "download_mode" not in (entry.get("written") or [])
    assert "wiki_page" in entry["field_reasons"]["download_mode"]
