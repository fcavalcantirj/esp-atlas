"""lilygo field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-04).

lilygo's store page (`lilygo.cc/products/<slug>`, the page a board record cites for the whole record) states its
product image as `og:image` (http) and `og:image:secure_url` (https), the same file its gallery leads with; its
schema.org Product names no image. The photo is that one og:image (vendor_extractors.page_image.og_photo).
Fixtures: jr/fixtures/vendor_images/SOURCES.md."""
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
