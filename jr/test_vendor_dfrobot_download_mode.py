"""The dfrobot × download_mode resolver (demand work resolver-ec351679d206ce6166195ecc).

DFRobot's wiki page (`wiki.dfrobot.com/dfr<sku>`, the page a board record cites for the whole record) never names
download mode in a sentence the shared extractor takes; it states how to put the board in it as the resolution of one
FAQ entry (`<div class="faq">`): "What will cause burning error?" … `<p><strong>How to solve</strong></p>` "Press Boot,
press RST and release both, then try burning again." The extractor quotes that one resolution whole, as the page writes
it, and nothing else (cite-or-omit). A resolution split per board revision (Beetle ESP32-C3: V1.0.0 / V2.0.0) is two
procedures and is omitted. Fixtures: jr/fixtures/doc_resolvers/dfrobot/ (pages as served, SOURCES.md)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

import board_backfill
from vendor_extractors import FIELD_SOURCES, dfrobot

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "dfrobot"
TODAY = "2026-12-27"
W = "https://wiki.dfrobot.com"
WIKI = {
    "beetle-esp32-c3": f"{W}/dfr0868/",
    "beetle-esp32-c6": f"{W}/dfr1117/",
    "firebeetle-2-esp32-c6": f"{W}/dfr1075/",
    "firebeetle-2-esp32-e": f"{W}/dfr0654/",
    "firebeetle-2-esp32-s3": f"{W}/dfr0975",
    "firebeetle-esp32": f"{W}/dfr0478/",
    "romeo-esp32-s3": f"{W}/dfr0994",
}
# copied from the pages: the "How to solve" text, its final period dropped (the `steps` convention)
STEPS = {
    "firebeetle-2-esp32-c6": "Press and hold BOOT, click RST, and then release the BOOT button to burn",
    "firebeetle-2-esp32-s3": "Press Boot, press RST and release both, then try burning again",
    "romeo-esp32-s3": "Press Boot, press RST and release both, then try burning again",
}


def _raw(board_id: str) -> str:
    return (FIX / f"{board_id}.html").read_text(encoding="utf-8")


# ─── the extractor ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id", sorted(STEPS))
def test_the_faq_resolution_is_quoted_whole_as_written(board_id):
    assert dfrobot.extract_download_mode(_raw(board_id), WIKI[board_id]) == {"mode": "manual", "steps": STEPS[board_id]}


@pytest.mark.parametrize("board_id", sorted(set(WIKI) - set(STEPS)))
def test_every_other_page_grounds_nothing(board_id):
    # Beetle ESP32-C3: "V1.0.0 please connect pin 9 to GND … V2.0.0 Keep pressing BOOT button first, …" (two
    # procedures, one per revision: which one is the board's would be a guess). Beetle ESP32-C6: a serial-print entry
    # only. FireBeetle 2 ESP32-E: an entry about the serial monitor "after uploading the program", answered "Press RST
    # button to reset and try again." (a reset, no BOOT: not the entry). FireBeetle ESP32: no FAQ.
    assert dfrobot.extract_download_mode(_raw(board_id), WIKI[board_id]) is None


def test_the_shared_extractor_misses_these_resolutions():
    # the gap this resolver closes: the page never writes "download mode", so the shared sentence extractor takes none
    for board_id in WIKI:
        assert board_backfill.extract_download_mode(board_backfill._visible_text(_raw(board_id))) is None


FAQ = '<div class="faq"><p>FAQ</p> <ul class="faq-content">{}</ul></div>'
QA = ('<li><div class="question"><span class="faq-question"><p><strong>{}</strong></p></span> '
      '<i class="iconfont icon-downarrow2"></i></div> <div class="answer"><span class="faq-answer">{}</span></div></li>')
REASON = "There is no delay or too short delay in Loop.<p></p>"
SOLVE = "<p><strong>How to solve</strong></p><p></p>"
GOOD = "Press Boot, press RST and release both, then try burning again."
BURN = "What will cause burning error?"


def _faq(*entries: str) -> str:
    return FAQ.format("".join(entries))


@pytest.mark.parametrize("raw", [
    "",
    f"<p>{GOOD}</p>",                                                       # no FAQ section: whose answer?
    _faq(QA.format(BURN, REASON + GOOD)),                                   # no resolution heading: still the reason
    _faq(QA.format("Drive multiple servos?", REASON + SOLVE + GOOD)),       # not a question about burning
    _faq(QA.format(BURN, REASON + SOLVE + "Add a delay in the loop, then try burning again.")),  # no BOOT held
    _faq(QA.format(BURN, REASON + SOLVE + "Press RST, then try burning again.")),  # no BOOT: a reset, not the entry
    _faq(QA.format(BURN, REASON + SOLVE + "Press Boot and release it.")),   # no reset: BOOT alone enters nothing
    _faq(QA.format(BURN, REASON + SOLVE + "Press Boot, press RST and release both.")),  # never says it is to burn
    _faq(QA.format(BURN, REASON + SOLVE + "Do not press Boot; press RST, then try burning again.")),  # negated
    _faq(QA.format(BURN, REASON + SOLVE + "No need to press Boot or RST: burning starts automatically.")),  # auto
    # Beetle ESP32-C3's shape: one resolution per board revision, each its own paragraph
    _faq(QA.format("Why burning error?", "<p><strong>Resolutions</strong></p><p>V1.0.0</p>please connect pin 9 to GND "
                   "and power on again, and burn again<p>V2.0.0</p>Keep pressing BOOT button first, click RST button, "
                   "and release BOOT button")),
    # a resolution that runs on into a list is never cut short
    _faq(QA.format(BURN, REASON + SOLVE + "Press Boot, press RST, then:<ul><li>release both and burn again</li></ul>")),
    # two different procedures across the FAQ: which one is the board's would be a guess
    _faq(QA.format(BURN, REASON + SOLVE + GOOD),
         QA.format("Still a burning error?", REASON + SOLVE + "Press and hold BOOT, click RST, and then release the BOOT "
                   "button to burn.")),
    # another chip's procedure
    _faq(QA.format("Burning error on the coprocessor?", REASON + SOLVE + GOOD)),
    _faq(QA.format(BURN, REASON + SOLVE + "On the ESP32-C3 coprocessor, press Boot, press RST and release both, then "
                   "try burning again.")),
    # two FAQ sections: whose is the board's
    _faq(QA.format(BURN, REASON + SOLVE + GOOD)) + _faq(QA.format(BURN, REASON + SOLVE + GOOD)),
    # a heading after the resolution that may qualify it is never cut off (only "Principle", the why, may follow)
    _faq(QA.format(BURN, REASON + SOLVE + GOOD + "<p><strong>Note</strong></p><p>On V1.0 boards connect IO0 to GND."
                   "</p>")),
    # a second resolution in the same answer
    _faq(QA.format(BURN, REASON + SOLVE + GOOD + SOLVE + "Connect IO9 to GND, then power on and burn again.")),
    # another entry states a procedure in another shape: which one is the board's would be a guess
    _faq(QA.format(BURN, REASON + SOLVE + GOOD), QA.format("Board not detected?", "Hold BOOT while plugging in USB.")),
    _faq(QA.format(BURN, REASON + SOLVE + GOOD), QA.format("Burning fails again?", "Hold BOOT and press RST.")),
    _faq(QA.format(BURN, REASON + SOLVE + GOOD), QA.format("Stuck?", "Enter download mode with the BOOT button.")),
    _faq(QA.format(BURN, REASON + SOLVE + GOOD), QA.format("Stuck?", "Connect pin 9 to GND and power on again.")),
    # entries the FAQ list does not hold are not its entries; a list in an unexpected shape is read as none
    _faq(QA.format("Serial port does not print?", "Check USB CDC.")) + "<ul>" + QA.format(BURN, REASON + SOLVE + GOOD)
    + "</ul>",
    '<div class="faq"><p>FAQ</p> <ul class="faq-content"><li>other</li>' + QA.format(BURN, REASON + SOLVE + GOOD)
    + "</ul></div>",
])
def test_anything_but_one_quotable_burning_resolution_is_omitted(raw):
    assert dfrobot.extract_download_mode(raw, WIKI["firebeetle-2-esp32-s3"]) is None


def test_the_resolution_ends_at_the_next_bold_heading():
    # FireBeetle 2 ESP32-C6's shape: "Principle" follows the resolution and is not part of it
    raw = _faq(QA.format(BURN, REASON + SOLVE + GOOD + "<p></p><p><strong>Principle</strong><br></p><p>During the "
                         "initialization process, ESP32 checks the BOOT pin.</p><p><br></p>"))
    assert dfrobot.extract_download_mode(raw, WIKI["firebeetle-2-esp32-s3"]) == {"mode": "manual",
                                                                                 "steps": GOOD.rstrip(".")}


def test_inline_tags_and_entities_are_text_as_the_page_shows_it():
    raw = _faq(QA.format(BURN, REASON + SOLVE + "<p>Press <strong>Boot</strong>, press <code>RST</code> &amp; release "
                         "both, then try burning again.</p>"))
    assert dfrobot.extract_download_mode(raw, WIKI["firebeetle-2-esp32-s3"]) == {
        "mode": "manual", "steps": "Press Boot, press RST & release both, then try burning again"}


def test_the_same_resolution_stated_twice_is_one_statement():
    raw = _faq(QA.format(BURN, REASON + SOLVE + GOOD), QA.format(BURN, REASON + SOLVE + GOOD))
    assert dfrobot.extract_download_mode(raw, WIKI["firebeetle-2-esp32-s3"]) == {"mode": "manual",
                                                                                 "steps": GOOD.rstrip(".")}


def test_the_resolutions_heading_reads_like_how_to_solve():
    raw = _faq(QA.format("Why burning error?", "<p><strong>Resolutions</strong></p>Keep pressing BOOT button first, "
                         "click RST button, and release BOOT button, then burn again"))
    assert dfrobot.extract_download_mode(raw, WIKI["firebeetle-2-esp32-s3"]) == {
        "mode": "manual",
        "steps": "Keep pressing BOOT button first, click RST button, and release BOOT button, then burn again"}


# ─── the page: the wiki page the board cites ──────────────────────────────────────────────────────

def test_the_field_source_is_registered_for_dfrobot():
    src = FIELD_SOURCES["dfrobot"]["download_mode"]
    assert src.html and src.extract is dfrobot.extract_download_mode
    assert src.candidates is dfrobot.wiki_page_candidates


@pytest.mark.parametrize("board_id", sorted(WIKI))
def test_the_page_is_the_wiki_page_the_board_cites(board_id):
    fm, _ = board_backfill.parse_frontmatter(REPO / "data" / "boards" / "dfrobot" / board_id / "board.md")
    assert dfrobot.wiki_page_candidates(fm) == [WIKI[board_id]]


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, board_id: str) -> Path:
    path = tmp_path / "data" / "boards" / "dfrobot" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(REPO / "data" / "boards" / "dfrobot" / board_id / "board.md", path)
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
    filled = tmp_path / "repo" / "data" / "boards" / "dfrobot" / board_id / "board.md"
    filled.parent.mkdir(parents=True)
    fm, body = board_backfill.parse_frontmatter(REPO / "data" / "boards" / "dfrobot" / board_id / "board.md")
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


@pytest.mark.parametrize("board_id", sorted(STEPS))
def test_backfill_writes_download_mode_with_the_vendor_doc_served(tmp_path, board_id):
    # the production path with every page it could read served: the vendor doc resolver's url (no trailing slash) and
    # the cited page answer the same content
    path = _board(tmp_path, board_id)
    url = WIKI[board_id]
    pages = {url: _raw(board_id), url.rstrip("/"): _raw(board_id)}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages), TODAY)
    assert "download_mode" in entry["written"]
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["download_mode"] == {"mode": "manual", "steps": STEPS[board_id]}


@pytest.mark.parametrize("board_id", sorted(set(WIKI) - set(STEPS)))
def test_backfill_writes_nothing_for_download_mode_from_a_page_that_states_none(tmp_path, board_id):
    path = _board(tmp_path, board_id)
    url = WIKI[board_id]
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw(board_id)}), TODAY, write=False)
    assert "download_mode" not in (entry.get("written") or [])
    assert "wiki_page" in entry["field_reasons"]["download_mode"]
