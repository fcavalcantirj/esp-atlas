"""m5stack field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-04).

m5stack's docs pages (`docs.m5stack.com/en/...`, the page a board record cites for the whole record) state no
og:image; each opens with the product's own gallery right under its title and SKU:
`<h1 id="basic" data-id="Basic">Basic</h1> <p><span class="product-sku">SKU:K001</span></p><div
class="carousel-container" …>`, whose first `<img … alt="Preview">` is the product shot. That image is the photo.
A page with two titles, a gallery that is not the title's, or a first image that is not a preview states no photo.
The page's PinMap image (a pin diagram) is never the photo. Fixtures: jr/fixtures/vendor_images/SOURCES.md."""
from __future__ import annotations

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
