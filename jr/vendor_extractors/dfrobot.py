"""dfrobot field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-05).

dfrobot's wiki page (`wiki.dfrobot.com/dfr<sku>/`, the page a board record cites for the whole record) states its
product image as one `og:image` on dfrobot's image host (`dfimg.dfrobot.com/enshop/…/DFR1117_Main_01_1200x630.jpg.webp`);
its JSON-LD declares articles and how-tos, no Product. The photo is that og:image (vendor_extractors.page_image.og_photo).
The wiki re-renders per request; the fixtures pin the page as served (jr/fixtures/vendor_images/SOURCES.md).

download_mode (resolver work resolver-ec351679d206ce6166195ecc, 2026-12-27): the same wiki page never writes "download
mode"; it states how to put the board in it as the resolution of one entry of its FAQ (`<div class="faq">`): the question
"What will cause burning error?" (burning is DFRobot's word for flashing), its answer the reasons, then a bold heading
`<p><strong>How to solve</strong></p>` and the steps, "Press Boot, press RST and release both, then try burning again."
That resolution is quoted whole, as the page writes it, when it holds BOOT, then resets the chip, releases, and says it is
to burn: the manual entry the schema's `steps` names. A resolution in another shape is omitted: Beetle ESP32-C3 (one per
board revision, V1.0.0 and V2.0.0, each its own paragraph: which one is the board's would be a guess), and so is the whole
FAQ when any other entry states a way into the mode (BOOT held, a strapping pin to GND, the mode by name) or a heading
other than "Principle" follows the resolution.
Unlike the lilygo FAQ extractor, the page need not name the mode: LILYGO's wiki writes "download mode" where it means it,
so there BOOT steps that never name it are ambiguous (T-Beam: omitted); DFRobot's wiki never writes it on any of these
pages, its word is "burn", and the one sentence binds the sequence (BOOT held through a reset) to burning. The
FireBeetle 2 ESP32-C6 answer's own "Principle" states the result: "the device enters into the programming mode".
Fixtures: jr/fixtures/doc_resolvers/dfrobot/SOURCES.md."""
from __future__ import annotations

import html
import re

from vendor_extractors.page_image import cited_page, og_photo

_WIKI_PAGE_RE = re.compile(r"^https://wiki\.dfrobot\.com/dfr\d+/?$")
OWN = ("dfrobot.com",)


def wiki_page_candidates(fm: dict) -> list[str]:
    """The one wiki.dfrobot.com product page the board record cites for the whole record (or its images), or []."""
    return cited_page(fm, _WIKI_PAGE_RE)


def extract_photo(raw: str, page_url: str) -> dict | None:
    """{"photo": <the page's one og:image>}, or None."""
    photo = og_photo(raw, page_url, OWN)
    return {"photo": photo} if photo else None


# the FAQ section: its list, and each entry of it, one after another, as the wiki renders them
_FAQ_RE = re.compile(r'<div\b[^>]*\bclass="faq"', re.I)
_LIST_OPEN_RE = re.compile(r'<div\b[^>]*\bclass="faq"[^>]*>\s*(?:<p>[^<]*</p>\s*)?<ul\b[^>]*\bclass="faq-content"[^>]*>', re.I)
_ENTRY_RE = re.compile(r'\s*<li>\s*<div class="question">\s*<span class="faq-question">(?P<question>.*?)</span>\s*'
                       r'(?:<i\b[^>]*>\s*</i>\s*)?</div>\s*<div class="answer">\s*<span class="faq-answer">(?P<answer>.*?)'
                       r'</span>\s*</div>\s*</li>', re.I | re.S)
_LIST_CLOSE_RE = re.compile(r"\s*</ul>", re.I)
# a bold heading inside an answer; the resolution's own heading; the one heading that may follow it ("Principle", the
# why: it states no step)
_HEADING_RE = re.compile(r"<p>\s*<strong>(?P<title>[^<]*)</strong>\s*(?:<br\s*/?>\s*)*</p>", re.I)
_SOLVE_TITLE_RE = re.compile(r"^\s*(?:How to solve|Resolutions?|Solutions?)\s*$", re.I)
_AFTER_TITLE_RE = re.compile(r"^\s*Principle\s*$", re.I)
_EMPTY_P_RE = re.compile(r"<p>\s*(?:<br\s*/?>\s*)*</p>", re.I)
_ONE_P_RE = re.compile(r"^<p>(?P<inner>(?:(?!<p\b|</p>).)*)</p>$", re.I | re.S)
# inline tags are text as the page shows it; a line break is a space; any other tag is a block the resolution cannot hold
_INLINE_TAG_RE = re.compile(r"</?(?:a|b|code|em|i|span|strong|sub|sup|u)\b[^>]*>|<br\s*/?>", re.I)
_BURNING_QUESTION_RE = re.compile(r"\b(?:burn|flash|upload|download|program)", re.I)
# what makes a resolution about entering the mode: the BOOT button, a reset button, or the strapping pin
_TOPIC_RE = re.compile(r"\bboot\b|\b(?:RST|reset)\b|\b(?:GPIO|IO|pin\s*)\d+\b", re.I)
# the instruction: hold BOOT, then reset the chip (BOOT held through the reset), release, and burn
_BOOT_ENGAGE_RE = re.compile(r"\b(?:press(?:\s+and\s+hold)?|hold(?:\s+down)?|keep\s+pressing)\s+(?:the\s+)?boot\b", re.I)
_RESET_RE = re.compile(r"\b(?:click|press|tap)\s+(?:the\s+)?(?:RST|reset|EN)\b", re.I)
_RELEASE_RE = re.compile(r"\brelease\b", re.I)
_BURN_RE = re.compile(r"\bburn", re.I)
_NOT_MANUAL_RE = re.compile(r"\b(?:do not|don't|never|avoid|no need)\b|\bautomatic", re.I)
_OTHER_CHIP_RE = re.compile(r"\bESP32|\bcoprocessor\b|\bkeyboard\b|\bMCU\b", re.I)
# another entry that states a way into the mode, in any shape: then which procedure is the board's would be a guess
_PROCEDURE_RE = re.compile(_BOOT_ENGAGE_RE.pattern + r"|\b(?:download|bootloader|programming) mode\b"
                           r"|\b(?:connect|short)\s+(?:the\s+)?(?:pin\s*|GPIO|IO)\d+\s+to\s+GND\b", re.I)
_STEPS_MAX = 400
_UNQUOTABLE = object()  # an entry that states a procedure the extractor cannot quote whole


def _text(fragment: str) -> str | None:
    """The fragment's visible text, or None when it holds a block tag (its text would run on across blocks)."""
    fragment = _INLINE_TAG_RE.sub(lambda m: " " if m.group(0).lower().startswith("<br") else "", fragment)
    if "<" in fragment:
        return None
    return re.sub(r"\s+", " ", html.unescape(fragment)).strip()


def _visible(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", fragment))).strip()


def _entries(raw: str) -> list[tuple[str, str]] | None:
    """[(question html, answer html)] of the page's one FAQ list, or None when the page has no FAQ section or two, or
    its list holds anything but entries."""
    if len(_FAQ_RE.findall(raw)) != 1:
        return None
    opened = _LIST_OPEN_RE.search(raw)
    if opened is None:
        return None
    out, pos = [], opened.end()
    while (m := _ENTRY_RE.match(raw, pos)) is not None:
        out.append((m.group("question"), m.group("answer")))
        pos = m.end()
    return out if _LIST_CLOSE_RE.match(raw, pos) else None


def _resolution(answer: str) -> str | None:
    """The text of the answer's one-block resolution, "" when the answer has no resolution heading, None when it has
    two, the resolution is not one block (paragraphs per board revision, a list), or a heading other than "Principle"
    follows it (a note may qualify the steps: never cut off)."""
    headings = list(_HEADING_RE.finditer(answer))
    solves = [i for i, h in enumerate(headings) if _SOLVE_TITLE_RE.match(h.group("title"))]
    if not solves:
        return ""
    if len(solves) > 1:
        return None
    i = solves[0]
    end = len(answer)
    if i + 1 < len(headings):
        if not _AFTER_TITLE_RE.match(headings[i + 1].group("title")) or len(headings) > i + 2:
            return None
        end = headings[i + 1].start()
    body = _EMPTY_P_RE.sub("", answer[headings[i].end():end]).strip()
    one = _ONE_P_RE.match(body)
    return _text(one.group("inner") if one else body)


def _is_instruction(text: str) -> bool:
    engage, reset = _BOOT_ENGAGE_RE.search(text), _RESET_RE.search(text)
    return (engage is not None and reset is not None and engage.start() < reset.start()
            and _RELEASE_RE.search(text) is not None and _BURN_RE.search(text) is not None
            and _NOT_MANUAL_RE.search(text) is None and _OTHER_CHIP_RE.search(text) is None
            and len(text) <= _STEPS_MAX)


def _entry_steps(question: str, answer: str):
    """The entry's quotable steps; None when it states no procedure; _UNQUOTABLE when it states one in another shape."""
    q = _visible(question)
    if _BURNING_QUESTION_RE.search(q):
        text = _resolution(answer)
        if text is None:
            return _UNQUOTABLE
        if text and _TOPIC_RE.search(text):
            return text.rstrip(".").rstrip() if not _OTHER_CHIP_RE.search(q) and _is_instruction(text) else _UNQUOTABLE
    return _UNQUOTABLE if _PROCEDURE_RE.search(q + " " + _visible(answer)) else None


def extract_download_mode(raw: str, page_url: str) -> dict | None:
    """{"mode": "manual", "steps": <the one FAQ resolution of a burning error that puts the board in download mode, as
    written>}; None when the page has no FAQ list or two, an entry states a way into the mode in another shape, or the
    FAQ states two different procedures."""
    entries = _entries(raw or "")
    if entries is None:
        return None
    found: set[str] = set()
    for question, answer in entries:
        steps = _entry_steps(question, answer)
        if steps is _UNQUOTABLE:
            return None
        if steps:
            found.add(steps)
    return {"mode": "manual", "steps": found.pop()} if len(found) == 1 else None
