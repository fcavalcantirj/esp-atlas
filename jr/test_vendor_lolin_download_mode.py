"""The lolin × download_mode resolver (demand work resolver-42dd75d4a3026e60c4b17fae).

LOLIN's board page (`www.wemos.cc/en/latest/<family>/<board>.html`, the page a board record cites for the whole record)
never states how to enter download mode; it names its series' tutorials, and the Arduino one ("Get started with Arduino
[S2 series]") states it under "Upload Code": "Make S2 boards into Device Firmware Upgrade (DFU) mode." over a list, Hold
on Button 0 / Press Button Reset / Release Button 0 …. The field source reads the board page, follows its one Arduino
tutorial link, and quotes that one item whole, as the page writes it (cite-or-omit). A tutorial that states no such item
(D32, S3), or one whose item names another series (the C3 CircuitPython page says "Make S2 boards"), grounds nothing.
Fixtures: jr/fixtures/doc_resolvers/lolin/ (pages as served, SOURCES.md)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

import board_backfill
from vendor_extractors import FIELD_SOURCES, lolin

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "lolin"
TODAY = "2026-12-31"
B = "https://www.wemos.cc/en/latest"
DOC = {
    "lolin-c3-mini": f"{B}/c3/c3_mini.html",
    "lolin-d32": f"{B}/d32/d32.html",
    "lolin-d32-pro": f"{B}/d32/d32_pro.html",
    "lolin-s2-mini": f"{B}/s2/s2_mini.html",
    "lolin-s3": f"{B}/s3/s3.html",
    "lolin-s3-mini": f"{B}/s3/s3_mini.html",
}
TUTORIAL = {
    "lolin-c3-mini": f"{B}/tutorials/c3/get_started_with_arduino_c3.html",
    "lolin-d32": f"{B}/tutorials/d32/get_started_with_arduino_d32.html",
    "lolin-d32-pro": f"{B}/tutorials/d32/get_started_with_arduino_d32.html",
    "lolin-s2-mini": f"{B}/tutorials/s2/get_started_with_arduino_s2.html",
    "lolin-s3": f"{B}/tutorials/s3/get_started_with_arduino_s3.html",
    "lolin-s3-mini": f"{B}/tutorials/s3/get_started_with_arduino_s3.html",
}
# copied from the pages: the item and its list as the page shows them, its final period dropped (the `steps` convention)
STEPS = {
    "lolin-c3-mini": "Make C3 boards into Device Firmware Upgrade (DFU) mode. Hold on Button 9 Press Button Reset "
                     "Release Button 9 When you hear the prompt tone on usb reconnection",
    "lolin-s2-mini": "Make S2 boards into Device Firmware Upgrade (DFU) mode. Hold on Button 0 Press Button Reset "
                     "Release Button 0 When you hear the prompt tone on usb reconnection",
}


def _page(name: str) -> str:
    return (FIX / f"{name}.html").read_text(encoding="utf-8")


def _tutorial(board_id: str) -> str:
    return _page(TUTORIAL[board_id].rsplit("/", 1)[1][: -len(".html")])


# ─── the extractor: the tutorial page ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("board_id", sorted(STEPS))
def test_the_dfu_item_is_quoted_whole_as_written(board_id):
    assert lolin.extract_download_mode(_tutorial(board_id), TUTORIAL[board_id]) == {"mode": "manual",
                                                                                    "steps": STEPS[board_id]}


@pytest.mark.parametrize("name", ["get_started_with_arduino_d32", "get_started_with_arduino_s3"])
def test_a_tutorial_that_states_no_way_in_grounds_nothing(name):
    assert lolin.extract_download_mode(_page(name), f"{B}/tutorials/x/{name}.html") is None


def test_an_item_naming_another_series_grounds_nothing():
    # the C3 CircuitPython page: "Make S2 boards into Device Firmware Upgrade (DFU) mode." (whose steps those are is a guess)
    name = "get_started_with_circuitpython_c3"
    assert lolin.extract_download_mode(_page(name), f"{B}/tutorials/c3/{name}.html") is None


@pytest.mark.parametrize("board_id", sorted(DOC))
def test_the_board_page_itself_grounds_nothing(board_id):
    assert lolin.extract_download_mode(_page(board_id), DOC[board_id]) is None


def test_the_shared_extractor_misses_these_items():
    # the gap this resolver closes: the page never writes "download mode" or "Boot"
    for board_id in STEPS:
        assert board_backfill.extract_download_mode(board_backfill._visible_text(_tutorial(board_id))) is None


H1 = '<h1>Get started with Arduino [S2 series]<a class="headerlink" href="#x" title="Link to this heading"></a></h1>'
LEAD = "<li><p>Make S2 boards into <strong>Device Firmware Upgrade (DFU)</strong> mode.</p>"
HOLD = "<li><p>Hold on <strong>Button 0</strong></p></li>"
PRESS = "<li><p>Press <strong>Button Reset</strong></p></li>"
RELEASE = "<li><p>Release <strong>Button 0</strong> When you hear the prompt tone on usb reconnection</p></li>"
GOOD_STEPS = ("Make S2 boards into Device Firmware Upgrade (DFU) mode. Hold on Button 0 Press Button Reset Release "
              "Button 0 When you hear the prompt tone on usb reconnection")


def _item(*steps: str, lead: str = LEAD) -> str:
    return f'<ul class="simple">{lead}<ul>{"".join(steps)}</ul></li></ul>'


def _tut(*body: str, h1: str = H1) -> str:
    return f"<html><body>{h1}{''.join(body)}</body></html>"


def test_the_minimal_item_is_quoted():
    assert lolin.extract_download_mode(_tut(_item(HOLD, PRESS, RELEASE)), TUTORIAL["lolin-s2-mini"]) == {
        "mode": "manual", "steps": GOOD_STEPS}


@pytest.mark.parametrize("raw", [
    "",
    _tut(),                                                                       # no item
    _item(HOLD, PRESS, RELEASE),                                                  # no title: which series?
    _tut(_item(HOLD, PRESS, RELEASE), h1=H1 + H1),                                # two titles
    _tut(_item(HOLD, PRESS, RELEASE), h1="<h1>Get started with Arduino</h1>"),    # a title naming no series
    _tut(_item(HOLD, PRESS, RELEASE), h1=H1.replace("S2", "C3")),                 # the item is another series'
    _tut(_item(HOLD, RELEASE)),                                                   # no reset: holding enters nothing
    _tut(_item(PRESS, RELEASE)),                                                  # no hold
    _tut(_item(HOLD, PRESS)),                                                     # never released
    _tut(_item(PRESS, HOLD, RELEASE)),                                            # reset before the hold
    _tut(_item(HOLD, PRESS, RELEASE.replace("Button 0", "Button 9"))),            # releases another button
    _tut(_item(HOLD.replace("Hold on", "Do not hold"), PRESS, RELEASE)),          # negated
    _tut(_item(HOLD, PRESS, RELEASE, "<li><p>Press <strong>Button 0</strong> again</p></li>")),  # a fourth step
    _tut(_item(HOLD, PRESS, RELEASE, lead=LEAD.replace("Device Firmware Upgrade (DFU)", "deep sleep"))),  # another mode
    _tut(_item(HOLD, PRESS, RELEASE), _item(HOLD, PRESS, RELEASE.replace(" When", ", when"))),  # two items, two wordings
    _tut(_item(HOLD, PRESS, RELEASE), "<p>Or hold Button 0 while plugging in USB to enter DFU mode.</p>"),  # another way
    _tut(_item(HOLD, "<li><p>Press <strong>Button Reset</strong></p><ul><li><p>twice</p></li></ul></li>", RELEASE)),
])
def test_anything_but_one_quotable_dfu_item_is_omitted(raw):
    assert lolin.extract_download_mode(raw, TUTORIAL["lolin-s2-mini"]) is None


def test_the_same_item_stated_twice_is_one_statement():
    raw = _tut(_item(HOLD, PRESS, RELEASE), _item(HOLD, PRESS, RELEASE))
    assert lolin.extract_download_mode(raw, TUTORIAL["lolin-s2-mini"]) == {"mode": "manual", "steps": GOOD_STEPS}


# ─── the page: the board's own Arduino tutorial, named by the page the board cites ────────────────

def test_the_field_source_is_registered_for_lolin():
    src = FIELD_SOURCES["lolin"]["download_mode"]
    assert src.html and src.extract is lolin.extract_download_mode
    assert src.candidates is lolin.doc_page_candidates and src.locate is lolin.located_tutorial


@pytest.mark.parametrize("board_id", sorted(DOC))
def test_the_candidate_is_the_doc_page_the_board_cites(board_id):
    fm, _ = board_backfill.parse_frontmatter(REPO / "data" / "boards" / "lolin" / board_id / "board.md")
    assert lolin.doc_page_candidates(fm) == [DOC[board_id]]


@pytest.mark.parametrize("board_id", sorted(DOC))
def test_the_page_read_is_the_arduino_tutorial_the_doc_page_names(board_id):
    assert lolin.located_tutorial(_page(board_id), DOC[board_id]) == TUTORIAL[board_id]


TUTS = ('<section id="tutorials"><h2>Tutorials</h2><ul class="simple">{}</ul></section>')
LINK = '<li><p><a class="reference internal" href="{}"><span class="doc">{}</span></a></p></li>'
ARDUINO = LINK.format("../tutorials/s2/get_started_with_arduino_s2.html", "Get started with Arduino [S2 series]")


@pytest.mark.parametrize("raw", [
    "",
    TUTS.format(LINK.format("../tutorials/s2/get_started_with_micropython_s2.html",
                            "Get started with MicroPython [S2 series]")),             # no Arduino tutorial
    TUTS.format(ARDUINO + LINK.format("../tutorials/c3/get_started_with_arduino_c3.html",
                                      "Get started with Arduino [C3 series]")),       # two: which is the board's?
    ARDUINO,                                                                          # not in the Tutorials section
    TUTS.format(LINK.format("https://example.com/get_started_with_arduino_s2.html",
                            "Get started with Arduino [S2 series]")),                 # off the vendor's docs
    TUTS.format(ARDUINO) + TUTS.format(ARDUINO),                                      # two Tutorials sections
])
def test_a_page_naming_no_one_arduino_tutorial_locates_nothing(raw):
    assert lolin.located_tutorial(raw, DOC["lolin-s2-mini"]) is None


def test_the_same_tutorial_named_twice_is_one_page():
    raw = TUTS.format(ARDUINO + ARDUINO)
    assert lolin.located_tutorial(raw, DOC["lolin-s2-mini"]) == TUTORIAL["lolin-s2-mini"]


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, board_id: str) -> Path:
    path = tmp_path / "data" / "boards" / "lolin" / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(REPO / "data" / "boards" / "lolin" / board_id / "board.md", path)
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
    filled = tmp_path / "repo" / "data" / "boards" / "lolin" / board_id / "board.md"
    filled.parent.mkdir(parents=True)
    fm, body = board_backfill.parse_frontmatter(REPO / "data" / "boards" / "lolin" / board_id / "board.md")
    fm["download_mode"] = {"mode": "manual", "steps": "x"}
    fm["sources"] = [*(fm.get("sources") or []), {"field": "download_mode", "url": "https://example.invalid/",
                                                  "verified": TODAY}]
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


def _served(board_id: str) -> dict:
    return {DOC[board_id]: _page(board_id), TUTORIAL[board_id]: _tutorial(board_id)}


@pytest.mark.parametrize("board_id", sorted(STEPS))
def test_backfill_writes_download_mode_cited_to_the_tutorial(tmp_path, board_id):
    path = _board(tmp_path, board_id)
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(_served(board_id)), TODAY)
    assert "download_mode" in entry["written"]
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["download_mode"] == {"mode": "manual", "steps": STEPS[board_id]}
    cited = [s for s in fm["sources"] if s["field"] == "download_mode"]
    assert cited == [{"field": "download_mode", "url": TUTORIAL[board_id], "verified": TODAY}]


@pytest.mark.parametrize("board_id", sorted(set(DOC) - set(STEPS)))
def test_backfill_writes_nothing_for_download_mode_from_a_tutorial_that_states_none(tmp_path, board_id):
    path = _board(tmp_path, board_id)
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(_served(board_id)), TODAY, write=False)
    assert "download_mode" not in (entry.get("written") or [])
    assert "doc_page" in entry["field_reasons"]["download_mode"]


def test_backfill_writes_nothing_when_the_tutorial_is_unreachable(tmp_path):
    board_id = "lolin-s2-mini"
    path = _board(tmp_path, board_id)
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({DOC[board_id]: _page(board_id)}), TODAY,
                                          write=False)
    assert "download_mode" not in (entry.get("written") or [])
    assert "doc_page" in entry["field_reasons"]["download_mode"]
