"""The lilygo × download_mode resolver (demand work resolver-4d1f466517db913ef570a8db).

LILYGO's store page (`lilygo.cc/products/<slug>`, the vendor doc page) never states how to enter download mode; the
board's page on LILYGO's documentation site (`wiki.lilygo.cc/products/<series>/<slug>/`) does, as one entry of its FAQ
section (`<h2 id="faq">`): `<li><p><strong>Q. Upload keeps failing?</strong><br> A. Hold the BOOT button while …</p>
</li>`. The extractor quotes that one answer whole, as the page writes it, and nothing else (cite-or-omit). A FAQ that
states the mode in another form (T-Display-S3: a bold line over a bullet list) is omitted: it cannot be quoted whole.
Fixtures: jr/fixtures/doc_resolvers/lilygo/ (pages as served, SOURCES.md)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import board_backfill
from vendor_extractors import FIELD_SOURCES, lilygo

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "lilygo"
TODAY = "2026-12-24"
WIKI = {
    "lilygo-t-beam": "https://wiki.lilygo.cc/products/t-beam-series/t-beam/",
    "lilygo-t-beam-supreme": "https://wiki.lilygo.cc/products/t-beam-series/t-beam-supreme/",
    "lilygo-t-deck": "https://wiki.lilygo.cc/products/t-deck-series/t-deck/",
    "lilygo-t-display-s3": "https://wiki.lilygo.cc/products/t-display-series/t-display-s3/",
    "lilygo-t-dongle-s3": "https://wiki.lilygo.cc/products/t-dongle-series/t-dongle-s3/",
}
# copied from the pages: the FAQ answer's text, its final period dropped (the `steps` convention)
STEPS = {
    "lilygo-t-beam-supreme": "Ensure USB CDC On Boot is enabled. Hold the BOOT button and click RESET to enter download mode",
    "lilygo-t-deck": ("Hold the trackball center button (BOOT), then insert USB, then click Upload. After completion, "
                      "press RST to exit download mode"),
    "lilygo-t-dongle-s3": ("Hold the BOOT button while plugging the T-Dongle-S3 into the computer USB port to enter "
                           "download mode. After flashing, unplug and power it again. Do not hold BOOT while powering on "
                           "for normal startup"),
}


def _raw(board_id: str) -> str:
    return (FIX / f"{board_id}.wiki.html").read_text(encoding="utf-8")


# ─── the extractor ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id", sorted(STEPS))
def test_the_faq_answer_is_quoted_whole_as_written(board_id):
    assert lilygo.extract_download_mode(_raw(board_id), WIKI[board_id]) == {"mode": "manual", "steps": STEPS[board_id]}


def test_a_page_whose_faq_never_names_download_mode_grounds_nothing():
    # T-Beam: its FAQ answers other questions only
    assert lilygo.extract_download_mode(_raw("lilygo-t-beam"), WIKI["lilygo-t-beam"]) is None


def test_a_faq_that_states_the_mode_in_a_form_it_cannot_quote_whole_grounds_nothing():
    # T-Display-S3: "Can't upload any sketch，Please enter the upload mode manually." over a bullet list, no Q./A. entry
    assert lilygo.extract_download_mode(_raw("lilygo-t-display-s3"), WIKI["lilygo-t-display-s3"]) is None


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
    _faq(QA.format("Cannot flash?", "", "<code>Hold</code> the BOOT button:</p><ul><li>then download mode</li></ul><p>")),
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
    return path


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


@pytest.mark.parametrize("board_id", ["lilygo-t-beam", "lilygo-t-display-s3"])
def test_backfill_writes_nothing_for_download_mode_from_a_page_that_states_none(tmp_path, board_id):
    path = _board(tmp_path, board_id)
    url = WIKI[board_id]
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw(board_id)}), TODAY, write=False)
    assert "download_mode" not in (entry.get("written") or [])
    assert "wiki_page" in entry["field_reasons"]["download_mode"]
