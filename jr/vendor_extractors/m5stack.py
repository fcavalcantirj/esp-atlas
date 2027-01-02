"""m5stack field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-04).

m5stack's docs pages (`docs.m5stack.com/en/...`, the page a board record cites for the whole record) state no
og:image; each opens with the product's own gallery right under its title and SKU:
`<h1 id="basic" data-id="Basic">Basic</h1> <p><span class="product-sku">SKU:K001</span></p><div
class="carousel-container" …>`, whose first `<img … alt="Preview">` is the product shot. That image is the photo.
A page with two titles, a gallery that is not the title's, or a first image that is not a preview states no photo.
The page's PinMap image (a pin diagram) is never the photo. Fixtures: jr/fixtures/vendor_images/SOURCES.md.

download_mode (resolver work resolver-bd89e838b9e40c067108c5df, 2026-12-16): the same docs page states how to enter
download mode in one section of its "Learn" part, a tip box (`<div class="tip-title">Download Mode</div> <div
class="tip-content">…</div>`, AtomS3) or a heading (`<h3 id="download-mode" …>Download Mode</h3> <p>…</p>`, Cardputer),
never in one sentence the shared extractor can take (its first sentence runs on from the flattened spec table). The
section is quoted whole, as the page writes it: a precondition before the button sequence ("Set the side power switch
… to the OFF position") is part of the instruction. Fixtures: jr/fixtures/doc_resolvers/m5stack/SOURCES.md.
A docs page with no such section (Basic, Core2, Fire, Atom-Lite: resolver work resolver-0f6c35d9ecc08abc3cfa897e,
2027-01-02) names its own "<Product> UiFlow2 Quick Start" guide (`/en/uiflow2/<slug>/program`), titled "<Product>: Flash
Firmware & Run Code", whose flashing step states how the device enters download mode: "Connect the device to the
computer with a USB cable. After the device powers on, plug in the USB port to enter download mode." (manual, quoted from
the step's start through that sentence), or "... plugging in the USB port will automatically enter download mode." (auto).
That guide is the page read and cited.

usb_serial (resolver work resolver-4159ba53d429e79a2ec02bf0, 2026-12-20): the same docs page names the board's USB bridge
in its "USB Driver" section (`<h3 id="usb-driver" …>USB Driver</h3>`), by the driver to install: "manually installing the
FTDI VCP driver" (Atom-Lite, StickC, StickC-Plus), "CP34X drivers (for CH9102)" (StickC-Plus2). The one driver family the
section names is the bridge; a section naming two ("Two driver-chip versions … CP2104 … CH9102": Basic, Fire), a family
the schema enum has no value for (CP2104, CH552), or a page naming another bridge anywhere else states no one bridge.

dimensions_mm (resolver work resolver-a33ba4d618af789b189390cc, 2026-12-30): the same docs page states the board's size
in one row of its spec table, `<tr><td>Product Size</td> <td>54.0 x 54.0 x 28.6mm</td></tr>` (Basic: "54.0 × 54.0 × 17.0
mm"), and some pages again in prose ("The product size is 24.0 x 24.0 x 13.0mm"). "Package Size" is the box, never read.
Every "product size" the page mentions must state one size in millimetres, and all the same: a cell naming two (CoreS3's
"Whole set (CoreS3+DinBase)" and "Main unit (CoreS3)"), a comparison row, or a prose size that differs from the row
(AtomS3: 13.0mm high, its row 12.9mm) states no one size."""
from __future__ import annotations

import html
import re

from vendor_extractors.page_image import attrs, cited_page, image_url

_DOC_PAGE_RE = re.compile(r"^https://docs\.m5stack\.com/en/[^?#\s]+$")
# m5stack's own image hosts, as its docs pages serve them (2026-12-04): its CDN and its two Aliyun OSS buckets
OWN = ("m5stack.com", "m5stack.oss-cn-shenzhen.aliyuncs.com", "m5stack-doc.oss-cn-shenzhen.aliyuncs.com")
_H1 = re.compile(r"<h1\b[^>]*>.*?</h1>", re.I | re.S)
_GALLERY = re.compile(r'\s*(?:<p>\s*<span class="product-sku">[^<]*</span>\s*</p>\s*)?'
                      r'<div\b[^>]*\bclass="[^"]*\bcarousel-container\b[^"]*"', re.I)
_IMG = re.compile(r"<img\b[^>]*>", re.I)


def doc_page_candidates(fm: dict) -> list[str]:
    """The one docs.m5stack.com page the board record cites for the whole record (or its images), or []."""
    return cited_page(fm, _DOC_PAGE_RE)


def extract_photo(raw: str, page_url: str) -> dict | None:
    """{"photo": <the product gallery's first image>}, or None when the page states no such gallery."""
    raw = raw or ""
    titles = list(_H1.finditer(raw))
    if len(titles) != 1:
        return None
    gallery = _GALLERY.match(raw, titles[0].end())
    if not gallery:
        return None
    img = _IMG.search(raw, gallery.end())
    if not img:
        return None
    a = attrs(img.group(0))
    if a.get("alt") != "Preview" or not a.get("src"):
        return None
    photo = image_url(a["src"], page_url, OWN)
    return {"photo": photo} if photo else None


# a "Download Mode" section: a tip box titled so (its content block), or a heading so named (up to the next heading:
# a tip box inside it is part of it)
_DOWNLOAD_SECTION_RES = (
    re.compile(r'<div class="tip-title">\s*Download Mode\s*</div>\s*<div class="tip-content">(?P<body>.*?)</div>',
               re.I | re.S),
    re.compile(r"<h([2-6])\b[^>]*>\s*Download Mode\s*</h\1>(?P<body>.*?)(?=<h[1-6]\b|$)", re.I | re.S),
)
# an instruction, not a result: an affirmative engage action (a bare "release" presupposes a hold it never states)
_ENGAGE_RE = re.compile(r"\b(?:press(?:ing)?|hold(?:ing)?|connect(?:ing)?|plug)\b", re.I)
# not a manual entry: an automatic one, or leaving the mode
_AUTOMATIC_RE = re.compile(r"\bautomatic", re.I)
_EXIT_RE = re.compile(r"\b(?:exit|exits|exiting|leave|leaves|leaving|quit)\b", re.I)
# inline tags are text as the page shows it ("the <code>G0</code>." is "the G0."); any other tag separates words
_INLINE_TAG_RE = re.compile(r"</?(?:a|b|code|em|i|span|strong|sub|sup|u)\b[^>]*>", re.I)
_STEPS_MAX = 600


def download_mode_page_candidates(fm: dict) -> list[str]:
    """The one docs.m5stack.com page the board record cites for the whole record (or its download_mode), or []."""
    return cited_page(fm, _DOC_PAGE_RE, fields=("*", "download_mode"))


def _plain(fragment: str) -> str:
    """A fragment's visible text: inline tags are text as the page shows it, any other tag separates words."""
    text = re.sub(r"(?s)<[^>]+>", " ", _INLINE_TAG_RE.sub("", fragment))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _section_text(body: str) -> str | None:
    """The section's visible text, or None when it holds another block (a nested one would end the match early)."""
    if re.search(r"<div\b", body, re.I):
        return None
    return _plain(body) or None


def _instruction(text: str | None) -> str | None:
    """The section's text when it is one complete manual instruction to enter download mode, else None."""
    if (not text or len(text) > _STEPS_MAX or "download mode" not in text.lower() or not _ENGAGE_RE.search(text)
            or _AUTOMATIC_RE.search(text) or _EXIT_RE.search(text)):
        return None
    return text.rstrip(".").rstrip()


_GUIDE_RE = re.compile(r"^https://docs\.m5stack\.com/en/uiflow2/[^/?#\s]+/program$")
# a docs page's link to its UiFlow2 guide ("Basic UiFlow2 Quick Start"; the Learn card's bare "UiFlow2" links it too)
_GUIDE_LINK_RE = re.compile(r'<a\b[^>]*\bhref="(?P<href>/en/uiflow2/[^/"?#]+/program)"[^>]*>(?P<text>.*?)</a>', re.I | re.S)
_GUIDE_TITLE_RE = re.compile(r"(?P<name>[^:]+): Flash Firmware & Run Code")
# the guide's flashing step: its heading ("2. Flash UiFlow2 Firmware", "2. UiFlow2 Firmware Flashing") up to the next
_FLASH_STEP_RE = re.compile(r"<h2\b[^>]*>(?:(?!</h2>).)*UiFlow2 Firmware(?:(?!</h2>).)*</h2>(?P<body>.*?)(?=<h2\b|$)",
                            re.I | re.S)
_FIRMWARE_FOR_RE = re.compile(r"firmware for\s*<code>(?P<name>[^<]*)</code>", re.I)
_ITEM_RE = re.compile(r"<li\b[^>]*>(?P<item>.*?)</li>", re.I | re.S)
_ENTER_RE = re.compile(r"\benter(?:s|ing)?\b", re.I)
_NEGATION_RE = re.compile(r"\b(?:not|no|never|without)\b|n't\b", re.I)


def located_download_mode_page(raw: str, url: str) -> str | None:
    """The page that states the board's download mode: the docs page itself when it has a Download Mode section, else
    the one UiFlow2 guide it names as its own ("<its title> UiFlow2 Quick Start"); None when it names none, or
    several, or names it only for another product (then whose steps they are would be a guess)."""
    raw = raw or ""
    if any(p.search(raw) for p in _DOWNLOAD_SECTION_RES):
        return url
    body = _unchromed(raw)
    titles = _H1.findall(body)
    links = list(_GUIDE_LINK_RE.finditer(body))
    if len(titles) != 1 or len({m.group("href") for m in links}) != 1:
        return None
    own = f"{_plain(titles[0])} UiFlow2 Quick Start"
    if not any(_plain(m.group("text")) == own for m in links):
        return None
    return f"https://docs.m5stack.com{links[0].group('href')}"


def _entry(item: str) -> dict | None:
    """What one step of the guide states about entering download mode: auto, manual (the step from its start through
    the sentence naming the mode, as written), or None when it states no entry, a negated one, or leaving the mode."""
    sentences = re.split(r"(?<=[.!?])\s+", _plain(item))
    for i, sentence in enumerate(sentences):
        if "download mode" not in sentence.lower():
            continue
        steps = " ".join(sentences[:i + 1]).rstrip(".").rstrip()
        if (len(steps) > _STEPS_MAX or not _ENTER_RE.search(sentence) or _NEGATION_RE.search(sentence)
                or _EXIT_RE.search(sentence)):
            return None
        if _AUTOMATIC_RE.search(sentence):
            return {"mode": "auto"}
        return {"mode": "manual", "steps": steps} if _ENGAGE_RE.search(steps) else None
    return None


def _guide_download_mode(raw: str) -> dict | None:
    """The one download-mode entry the guide's flashing step states for the product its title names; None when the
    title names no one product, the step flashes another product's firmware, or it states no entry or two."""
    titles = _H1.findall(raw)
    title = _GUIDE_TITLE_RE.fullmatch(_plain(titles[0])) if len(titles) == 1 else None
    steps = [m.group("body") for m in _FLASH_STEP_RE.finditer(raw)]
    if title is None or not steps:
        return None
    firmware = {_plain(m.group("name")) for body in steps for m in _FIRMWARE_FOR_RE.finditer(body)}
    if firmware != {title.group("name").strip()}:
        return None
    items = [m.group("item") for body in steps for m in _ITEM_RE.finditer(body)]
    stated = [item for item in items if "download mode" in _plain(item).lower()]
    found = {tuple(sorted((e or {}).items())) for e in map(_entry, stated)}
    if len(found) != 1 or () in found:
        return None
    return dict(found.pop())


def extract_download_mode(raw: str, page_url: str) -> dict | None:
    """{"mode": "manual", "steps": <the page's one Download Mode section, as written>}; None when the page states no
    such section, two different ones, or any one that is not a complete manual instruction to enter download mode
    (then which one the board's is would be a guess: never pick another). A UiFlow2 guide states it in its flashing
    step instead (_guide_download_mode)."""
    if _GUIDE_RE.match(page_url or ""):
        return _guide_download_mode(_unchromed(raw))
    found = set()
    for pattern in _DOWNLOAD_SECTION_RES:
        for m in pattern.finditer(raw or ""):
            steps = _instruction(_section_text(m.group("body")))
            if steps is None:
                return None
            found.add(steps)
    return {"mode": "manual", "steps": found.pop()} if len(found) == 1 else None


# the "USB Driver" section: its heading up to the next heading
_USB_DRIVER_SECTION_RE = re.compile(r"<h([2-6])\b[^>]*>\s*USB Driver\s*</h\1>(?P<body>.*?)(?=<h[1-6]\b|$)", re.I | re.S)
# a USB bridge as a page names it (a part number or the FTDI driver) -> its family; a touch IC "FT6336U" is no bridge
_BRIDGE_RE = re.compile(r"\b(?:(?P<ftdi>ftdi|ft23[0-2]\w*)|(?P<ch9102>ch9102\w*)|(?P<ch340>ch340\w*)|(?P<ch343>ch343\w*)"
                        r"|(?P<cp2102n>cp2102n\w*)|(?P<cp2102>cp2102)|(?P<cp210x>cp210[13-9x]\w*)|(?P<ch552>ch552\w*))",
                        re.I)
# a family -> its usb_serial enum value (FTDI has none of its own: "other", as the shared extractor writes it); CP2104
# and CH552 are not in the enum, so a page naming them grounds nothing
_BRIDGE_VALUES = {"ftdi": "other", "ch9102": "ch9102", "ch340": "ch340", "ch343": "ch343", "cp2102n": "cp2102n",
                  "cp2102": "cp2102"}


_CHROME_RE = re.compile(r"(?is)<(script|style|header|nav|footer)\b[^>]*>.*?</\1>")


def _unchromed(raw: str) -> str:
    """The page's markup without scripts, styles or site chrome (header, nav, footer)."""
    return _CHROME_RE.sub(" ", raw or "")


def _visible(raw: str) -> str:
    """The page's text as a reader sees it: no scripts, styles or site chrome (header, nav, footer)."""
    return html.unescape(re.sub(r"(?s)<[^>]+>", " ", _unchromed(raw)))


def _bridges(text: str) -> set:
    return {m.lastgroup for m in _BRIDGE_RE.finditer(text)}


def extract_usb_serial(raw: str) -> str | None:
    """The usb_serial enum value of the one bridge family the page's one "USB Driver" section names; None when the page
    has no such section or two, the section names no family or two, the family has no enum value, or the page names
    another bridge outside the section (then which one is the board's would be a guess)."""
    sections = list(_USB_DRIVER_SECTION_RE.finditer(raw or ""))
    if len(sections) != 1:
        return None
    named = _bridges(_visible(sections[0].group("body")))
    if len(named) != 1 or _bridges(_visible(raw)) != named:
        return None
    return _BRIDGE_VALUES.get(named.pop())


# a size as the page writes it: two or three numbers, "x" or "×" between, in millimetres ("54.0 × 54.0 × 17.0 mm")
_NUM = r"(\d+(?:\.\d+)?)"
_SIZE = rf"{_NUM}\s*[x×]\s*{_NUM}(?:\s*[x×]\s*{_NUM})?\s*mm"
# the spec table's "Product Size" row and its one value cell (a comparison row of several products is no one board's)
_SIZE_ROW_RE = re.compile(r"<tr\b[^>]*>\s*<t[hd]\b[^>]*>\s*Product Size\s*</t[hd]>\s*<td\b[^>]*>(?P<cell>[^<]*)</td>"
                          r"\s*</tr>", re.I)
# the cell holds one size and nothing else (a cell naming two sizes is no one board's size)
_SIZE_CELL_RE = re.compile(rf"\s*{_SIZE}\s*")
# the prose some pages add: "The product size is 24.0 x 24.0 x 13.0mm, …"
_SIZE_PROSE_RE = re.compile(rf"\bproduct size is\s+{_SIZE}\b", re.I)
_SIZE_MENTION_RE = re.compile(r"\bproduct size\b", re.I)


def dimensions_page_candidates(fm: dict) -> list[str]:
    """The one docs.m5stack.com page the board record cites for the whole record (or its dimensions_mm), or []."""
    return cited_page(fm, _DOC_PAGE_RE, fields=("*", "dimensions_mm"))


def extract_dimensions_mm(raw: str, page_url: str) -> list[float] | None:
    """[length, width(, height)] in mm as the page's "Product Size" states them; None when any "product size" the page
    mentions is not one size in millimetres (a cell naming two, a comparison row, inches, no unit) or the page states two
    different sizes (then which one is the board's would be a guess). "Package Size" is the box: never read."""
    cells = [_SIZE_CELL_RE.fullmatch(html.unescape(m.group("cell"))) for m in _SIZE_ROW_RE.finditer(_unchromed(raw))]
    text = re.sub(r"\s+", " ", _visible(raw))
    stated = [c.groups() for c in cells if c] + [m.groups() for m in _SIZE_PROSE_RE.finditer(text)]
    if not stated or len(stated) != len(_SIZE_MENTION_RE.findall(text)):
        return None
    found = {tuple(float(n) for n in g if n is not None) for g in stated}
    return list(found.pop()) if len(found) == 1 else None
