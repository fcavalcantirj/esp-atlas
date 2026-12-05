"""lolin field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-05).

lolin's docs (`www.wemos.cc/en/latest/<family>/<board>.html`, the page a board record cites for the whole record) are a
Sphinx site with no og:image and no JSON-LD. Each opens with the board's two shots right under its title:
`<h1>S3<a class="headerlink" …></a></h1>` … `<img alt="TOP_IMG" src="../_images/s3_v1.0.0_1_16x16.jpg" />` then
`<img alt="BOTTOM_IMG" …>`. The photo is the top shot: the first image after the page's only <h1>, marked TOP_IMG, the
page's only TOP_IMG, on wemos.cc. Anything else states no photo. Fixtures: jr/fixtures/vendor_images/SOURCES.md."""
from __future__ import annotations

import re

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
