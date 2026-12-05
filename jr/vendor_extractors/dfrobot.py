"""dfrobot field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-05).

dfrobot's wiki page (`wiki.dfrobot.com/dfr<sku>/`, the page a board record cites for the whole record) states its
product image as one `og:image` on dfrobot's image host (`dfimg.dfrobot.com/enshop/…/DFR1117_Main_01_1200x630.jpg.webp`);
its JSON-LD declares articles and how-tos, no Product. The photo is that og:image (vendor_extractors.page_image.og_photo).
The wiki re-renders per request; the fixtures pin the page as served (jr/fixtures/vendor_images/SOURCES.md)."""
from __future__ import annotations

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
