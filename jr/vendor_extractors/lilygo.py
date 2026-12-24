"""lilygo field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-04).

lilygo's store page (`lilygo.cc/products/<slug>`, the page a board record cites for the whole record) states its
product image as `og:image` (http) and `og:image:secure_url` (https), the same file its gallery leads with; its
schema.org Product names no image. The photo is that one og:image (vendor_extractors.page_image.og_photo).
Fixtures: jr/fixtures/vendor_images/SOURCES.md.

The store page states no board size in text (only in pictures, resolver-a40bfd32be39c7b1342bade7, 2026-12-21); the
product's page on LILYGO's documentation site (`wiki.lilygo.cc/products/<series>/<slug>/`) does, as the "Dimensions"
row of its specification table (`<td>Dimensions</td><td>100 × 68 × 11 mm</td>`). Some wiki pages carry only a "Dimensions" heading over a
drawing: omitted. Fixtures: jr/fixtures/doc_resolvers/lilygo/SOURCES.md."""
from __future__ import annotations

import re

from vendor_extractors.page_image import cited_page, og_photo

_PRODUCT_PAGE_RE = re.compile(r"^https://lilygo\.cc/products/[A-Za-z0-9-]+/?$")
OWN = ("lilygo.cc",)


def product_page_candidates(fm: dict) -> list[str]:
    """The one lilygo.cc product page the board record cites for the whole record (or its images), or []."""
    return cited_page(fm, _PRODUCT_PAGE_RE)


def extract_photo(raw: str, page_url: str) -> dict | None:
    """{"photo": <the page's one og:image>}, or None."""
    photo = og_photo(raw, page_url, OWN)
    return {"photo": photo} if photo else None


# The board's own wiki page. Its <series> folder is not derivable from the board id (t-deck -> t-deck-series, t5-e-paper-
# s3-pro -> t5-series) and the store page links only to the wiki root, so this is an explicit map: each page opened on
# 2026-12-21 (200, its <title> naming the board). The wiki has no T-QT Pro page: that board is not mapped.
WIKI_BASE = "https://wiki.lilygo.cc/products"
WIKI_PATHS: dict[str, str] = {
    "lilygo-t-beam": "t-beam-series/t-beam",
    "lilygo-t-beam-supreme": "t-beam-series/t-beam-supreme",
    "lilygo-t-deck": "t-deck-series/t-deck",
    "lilygo-t-display": "t-display-series/t-display",
    "lilygo-t-display-s3": "t-display-series/t-display-s3",
    "lilygo-t-display-s3-amoled": "t-display-series/t-display-s3-amoled",
    "lilygo-t-dongle-s3": "t-dongle-series/t-dongle-s3",
    "lilygo-t-embed": "t-embed-series/t-embed",
    "lilygo-t-watch-s3": "t-watch-series/t-watch-s3",
    "lilygo-t5-epaper-s3-pro": "t5-series/t5-e-paper-s3-pro",
}
_NUM = r"(\d+(?:\.\d+)?)"
_BY = r"\s*[×xX*]\s*"
# the spec table's two-cell row: the "Dimensions" label cell, then one cell holding the size alone (a note in
# parentheses may follow it), then the row ends. A qualified label ("Battery Dimensions") is another part's size, and a
# third cell is a comparison row (one size per variant): neither is this board's size.
_DIMENSIONS_ROW_RE = re.compile(
    rf"<tr>\s*<td[^>]*>\s*Dimensions\s*</td>\s*<td[^>]*>\s*{_NUM}{_BY}{_NUM}(?:{_BY}{_NUM})?\s*mm"
    r"(?:\s*\([^()<]*\))?\s*</td>\s*</tr>")


def wiki_page_candidates(fm: dict) -> list[str]:
    """The wiki page of the board's own product, or [] when the wiki has none for it."""
    path = WIKI_PATHS.get(fm.get("id") or "")
    return [f"{WIKI_BASE}/{path}/"] if path else []


def extract_dimensions_mm(raw: str, page_url: str) -> list[float] | None:
    """[length, width(, height)] in mm as the page's "Dimensions" spec row states them; None when the page states none
    in millimetres (inches are never converted) or states two different sizes."""
    found = {tuple(float(n) for n in m.groups() if n is not None) for m in _DIMENSIONS_ROW_RE.finditer(raw or "")}
    return list(found.pop()) if len(found) == 1 else None
