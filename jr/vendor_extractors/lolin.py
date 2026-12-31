"""lolin field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-05).

lolin's docs (`www.wemos.cc/en/latest/<family>/<board>.html`, the page a board record cites for the whole record) are a
Sphinx site with no og:image and no JSON-LD. Each opens with the board's two shots right under its title:
`<h1>S3<a class="headerlink" …></a></h1>` … `<img alt="TOP_IMG" src="../_images/s3_v1.0.0_1_16x16.jpg" />` then
`<img alt="BOTTOM_IMG" …>`. The photo is the top shot: the first image after the page's only <h1>, marked TOP_IMG, the
page's only TOP_IMG, on wemos.cc. Anything else states no photo. Fixtures: jr/fixtures/vendor_images/SOURCES.md.

download_mode (resolver work resolver-42dd75d4a3026e60c4b17fae, 2026-12-31): the board page never states how to enter
download mode; its "Tutorials" section (`<section id="tutorials">`) names the series' tutorials, and the Arduino one
(`../tutorials/s2/get_started_with_arduino_s2.html`, "Get started with Arduino [S2 series]") states it under "Upload
Code" as one list item over a nested list: "Make S2 boards into Device Firmware Upgrade (DFU) mode." then "Hold on Button
0", "Press Button Reset", "Release Button 0 When you hear the prompt tone on usb reconnection". LOLIN's word is DFU; the
procedure is the strapping-button entry the tutorial flashes through (BOOT held through a reset, then released). The
field source reads the page the board cites, follows its one Arduino tutorial link (FieldSource.locate) and quotes that
item whole, as the page shows it. Omitted: an item naming another series than the page's title (the C3 CircuitPython
page writes "Make S2 boards"), a list in another shape (no hold, no reset, a release of another button, a fourth step),
any other mention of the mode on the page, and a tutorial that states none (D32, S3: they name no way into the mode).
Fixtures: jr/fixtures/doc_resolvers/lolin/SOURCES.md."""
from __future__ import annotations

import html
import re
from urllib.parse import urldefrag, urljoin

from vendor_extractors.page_image import attrs, cited_page, image_url

_DOC_PAGE_RE = re.compile(r"^https://www\.wemos\.cc/en/latest/[^?#\s]+\.html$")
OWN = ("wemos.cc",)
_H1 = re.compile(r"<h1\b[^>]*>.*?</h1>", re.I | re.S)
_IMG = re.compile(r"<img\b[^>]*>", re.I)
TOP = "TOP_IMG"


def doc_page_candidates(fm: dict) -> list[str]:
    """The one www.wemos.cc docs page the board record cites for the whole record (or its images), or []."""
    return cited_page(fm, _DOC_PAGE_RE)


def extract_photo(raw: str, page_url: str) -> dict | None:
    """{"photo": <the top shot under the page's one title>}, or None."""
    raw = raw or ""
    titles = list(_H1.finditer(raw))
    if len(titles) != 1:
        return None
    if sum(1 for t in _IMG.findall(raw) if attrs(t).get("alt") == TOP) != 1:
        return None
    first = _IMG.search(raw, titles[0].end())
    if not first:
        return None
    a = attrs(first.group(0))
    if a.get("alt") != TOP or not a.get("src"):
        return None
    photo = image_url(a["src"], page_url, OWN)
    return {"photo": photo} if photo else None


# the board page's one Tutorials section, and the one Arduino tutorial it names, on the vendor's docs
_TUTORIALS_RE = re.compile(r'<section id="tutorials">(?P<body>.*?)</section>', re.I | re.S)
_LINK_RE = re.compile(r'<a\b[^>]*\bhref="(?P<href>[^"]+)"[^>]*>(?P<text>.*?)</a>', re.I | re.S)
_ARDUINO_RE = re.compile(r"^Get started with Arduino \[\w+ series\]$")
_TUTORIAL_PAGE_RE = re.compile(r"^https://www\.wemos\.cc/en/latest/tutorials/[^?#\s]+\.html$")
# the tutorial's title names its series; the item puts that series' boards into the mode, over a list of its steps
_SERIES_TITLE_RE = re.compile(r"^Get started with .+ \[(?P<series>\w+) series\]$")
_HEADERLINK_RE = re.compile(r'<a\b[^>]*\bclass="headerlink"[^>]*>.*?</a>', re.I | re.S)  # its text is an icon glyph
_P = r"<p>(?P<{}>(?:(?!</?(?:p|li|ul)\b).)*)</p>"
_ITEM_RE = re.compile(r"<li>\s*" + _P.format("lead") + r"\s*<ul\b[^>]*>(?P<list>(?:(?!</?ul\b).)*)</ul>\s*</li>", re.I | re.S)
_STEP_RE = re.compile(r"\s*<li>\s*" + _P.format("step") + r"\s*</li>\s*", re.I | re.S)
_MODE_RE = re.compile(r"Device Firmware Upgrade|\bDFU\b|download mode|bootloader", re.I)
_LEAD_RE = re.compile(r"^(?:Make|Put) (?P<series>\w+) boards into Device Firmware Upgrade \(DFU\) mode\.$")
_HOLD_RE = re.compile(r"^(?:Press and )?Hold(?: on| down)? (?:the )?Button (?P<button>\w+)$", re.I)
_RESET_RE = re.compile(r"^Press (?:the )?Button Reset$", re.I)
_RELEASE_RE = re.compile(r"^Release (?:the )?Button (?P<button>\w+)\b", re.I)
_INLINE_TAG_RE = re.compile(r"</?(?:a|b|code|em|i|span|strong|sub|sup|u)\b[^>]*>", re.I)
_STEPS_MAX = 400


def _text(fragment: str) -> str | None:
    """The fragment's visible text, or None when it holds a block tag (its text would run on across blocks)."""
    fragment = _INLINE_TAG_RE.sub("", fragment)
    if "<" in fragment:
        return None
    return re.sub(r"\s+", " ", html.unescape(fragment)).strip()


def _visible(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", fragment))).strip()


def located_tutorial(raw: str, page_url: str) -> str | None:
    """The one Arduino tutorial the board page's one Tutorials section names, on www.wemos.cc, or None."""
    sections = _TUTORIALS_RE.findall(raw or "")
    if len(sections) != 1:
        return None
    pages = {urldefrag(urljoin(page_url, m.group("href")))[0] for m in _LINK_RE.finditer(sections[0])
             if _ARDUINO_RE.match(_visible(m.group("text")))}
    if len(pages) != 1:
        return None
    page = pages.pop()
    return page if _TUTORIAL_PAGE_RE.match(page) else None


def _steps(lead: str | None, items: list[str], series: str) -> str | None:
    """The item's text when it puts the title's series into the mode with hold, reset, release of the one button."""
    m = _LEAD_RE.match(lead or "")
    if m is None or m.group("series").lower() != series.lower() or len(items) != 3:
        return None
    hold, reset, release = (_HOLD_RE.match(items[0]), _RESET_RE.match(items[1]), _RELEASE_RE.match(items[2]))
    if not (hold and reset and release) or hold.group("button").lower() != release.group("button").lower():
        return None
    text = " ".join([lead, *items]).rstrip(".").rstrip()
    return text if len(text) <= _STEPS_MAX else None


def _list_items(fragment: str) -> list[str] | None:
    """The visible text of each step of a flat list, or None when it holds anything but one-paragraph steps."""
    out, pos = [], 0
    while (m := _STEP_RE.match(fragment, pos)) is not None:
        text = _text(m.group("step"))
        if not text:
            return None
        out.append(text)
        pos = m.end()
    return out if pos == len(fragment) else None


def extract_download_mode(raw: str, page_url: str) -> dict | None:
    """{"mode": "manual", "steps": <the tutorial's one DFU-mode item and its steps, as written>}; None when the page
    has no one series title, an item naming the mode is in another shape or another series, the mode is named outside
    such items, or the items state two different procedures."""
    raw = raw or ""
    titles = list(_H1.finditer(raw))
    if len(titles) != 1:
        return None
    title = _SERIES_TITLE_RE.match(_visible(_HEADERLINK_RE.sub("", titles[0].group(0))))
    if title is None:
        return None
    body = raw[titles[0].end():]
    found, mentions = set(), 0
    for m in _ITEM_RE.finditer(body):
        lead = _text(m.group("lead"))
        if lead is None or not _MODE_RE.search(lead):
            continue
        items = _list_items(m.group("list"))
        steps = _steps(lead, items or [], title.group("series"))
        if steps is None:
            return None
        found.add(steps)
        mentions += len(_MODE_RE.findall(lead))
    if mentions != len(_MODE_RE.findall(_visible(body))):
        return None
    return {"mode": "manual", "steps": found.pop()} if len(found) == 1 else None
