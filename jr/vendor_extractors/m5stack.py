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
… to the OFF position") is part of the instruction. Fixtures: jr/fixtures/doc_resolvers/m5stack/SOURCES.md."""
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
_NOT_MANUAL_ENTRY_RE = re.compile(r"\bautomatic|\b(?:exit|exits|exiting|leave|leaves|leaving|quit)\b", re.I)
# inline tags are text as the page shows it ("the <code>G0</code>." is "the G0."); any other tag separates words
_INLINE_TAG_RE = re.compile(r"</?(?:a|b|code|em|i|span|strong|sub|sup|u)\b[^>]*>", re.I)
_STEPS_MAX = 600


def download_mode_page_candidates(fm: dict) -> list[str]:
    """The one docs.m5stack.com page the board record cites for the whole record (or its download_mode), or []."""
    return cited_page(fm, _DOC_PAGE_RE, fields=("*", "download_mode"))


def _section_text(body: str) -> str | None:
    """The section's visible text, or None when it holds another block (a nested one would end the match early)."""
    if re.search(r"<div\b", body, re.I):
        return None
    text = re.sub(r"(?s)<[^>]+>", " ", _INLINE_TAG_RE.sub("", body))
    return re.sub(r"\s+", " ", html.unescape(text)).strip() or None


def _instruction(text: str | None) -> str | None:
    """The section's text when it is one complete manual instruction to enter download mode, else None."""
    if (not text or len(text) > _STEPS_MAX or "download mode" not in text.lower() or not _ENGAGE_RE.search(text)
            or _NOT_MANUAL_ENTRY_RE.search(text)):
        return None
    return text.rstrip(".").rstrip()


def extract_download_mode(raw: str, page_url: str) -> dict | None:
    """{"mode": "manual", "steps": <the page's one Download Mode section, as written>}; None when the page states no
    such section, two different ones, or any one that is not a complete manual instruction to enter download mode
    (then which one the board's is would be a guess: never pick another)."""
    found = set()
    for pattern in _DOWNLOAD_SECTION_RES:
        for m in pattern.finditer(raw or ""):
            steps = _instruction(_section_text(m.group("body")))
            if steps is None:
                return None
            found.add(steps)
    return {"mode": "manual", "steps": found.pop()} if len(found) == 1 else None
