"""sparkfun field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-04).

sparkfun's store page (`www.sparkfun.com/<slug>.html`, the page a board record cites for the whole record) states its
product image as `og:image` (a resized copy: `…/WRL-24408-ESP-32-S3-Feature.jpg?optimize=low&…&width=265`), and its
schema.org Product leads with the same file. The photo is that og:image without its resize query
(vendor_extractors.page_image.og_photo). Fixtures: jr/fixtures/vendor_images/SOURCES.md."""
from __future__ import annotations

import re

from vendor_extractors.page_image import cited_page, og_photo

_PRODUCT_PAGE_RE = re.compile(r"^https://www\.sparkfun\.com/[a-z0-9-]+\.html$")
OWN = ("sparkfun.com",)


def product_page_candidates(fm: dict) -> list[str]:
    """The one sparkfun.com product page the board record cites for the whole record (or its images), or []."""
    return cited_page(fm, _PRODUCT_PAGE_RE)


def extract_photo(raw: str, page_url: str) -> dict | None:
    """{"photo": <the page's one og:image>}, or None."""
    photo = og_photo(raw, page_url, OWN)
    return {"photo": photo} if photo else None
