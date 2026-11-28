"""adafruit field extractors (resolver work resolver-0cc6631792bcf99e9934f54b, 2026-11-28).

adafruit's Learn guides never state a board's size; its product page (`www.adafruit.com/product/<n>`) does, in
its Technical Details: "Product Dimensions: 52.4mm x 22.8mm x 7.2mm / 2.1" x 0.9" x 0.3"". Fixtures and their
URLs: jr/fixtures/doc_resolvers/adafruit/SOURCES.md."""
from __future__ import annotations

import re

_PRODUCT_PAGE_RE = re.compile(r"^https://www\.adafruit\.com/product/\d+/?$")
_MM = r"(\d+(?:\.\d+)?)\s*mm"
_DIMENSIONS_RE = re.compile(rf"Product Dimensions:\s*{_MM}\s*[x×]\s*{_MM}(?:\s*[x×]\s*{_MM})?", re.I)


def product_page_candidates(fm: dict) -> list[str]:
    """The adafruit product page the board record itself cites for the whole record (`field: '*'`) or for its
    dimensions, or [] when it cites none or several distinct ones (which one is this board would be a guess). A
    product link cited for one other field may be an accessory's page (a FeatherWing, a battery): never read."""
    urls = {s.get("url") for s in fm.get("sources") or []
            if isinstance(s, dict) and s.get("field") in ("*", "dimensions_mm")}
    pages = sorted(u for u in urls if isinstance(u, str) and _PRODUCT_PAGE_RE.match(u))
    return pages if len(pages) == 1 else []


def extract_dimensions_mm(text: str) -> list[float] | None:
    """[length, width(, height)] in mm as the page's "Product Dimensions:" line states them; None when the page
    states none in millimetres (inches are never converted) or states two different sizes."""
    found = {tuple(float(n) for n in m.groups() if n is not None) for m in _DIMENSIONS_RE.finditer(text or "")}
    return list(found.pop()) if len(found) == 1 else None
