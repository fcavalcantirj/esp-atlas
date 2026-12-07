"""adafruit field extractors (resolver work resolver-0cc6631792bcf99e9934f54b, 2026-11-28: dimensions_mm;
resolver-997b68a379143d15090ef38a, 2026-11-29: download_mode; the board photo resolver, 2026-12-04: images;
resolver-cccfbf4d131803d86b892949, 2026-12-07: dimensions_mm for a board that cites only its Learn guide).

adafruit's Learn guides never state a board's size in text (only as a fab print drawing, in inches); its product page
(`www.adafruit.com/product/<n>`) does, in its Technical Details: "Product Dimensions: 52.4mm x 22.8mm x 7.2mm / 2.1" x
0.9" x 0.3"", or on older pages "Dimensions: Overall length: 85mm Width: 56mm Height: 10.8mm". A board that cites no
product page is sized from the one its cited Learn guide names: the guide's one product badged "Primary".

adafruit's Learn guide overview never states how to enter the ESP32-S2/S3 ROM bootloader; the guide's Factory Reset
page (`learn.adafruit.com/<guide>/factory-reset`) does, under "Step 2. Enter ROM bootloader mode": "... To enter the
bootloader: Press and hold the BOOT/DFU button down. ... Press and release the Reset button. ... Now you can release
the BOOT/DFU button." The whole step is quoted, heading to release: some boards state a precondition before the
sequence ("Turn on the On/Off switch ..."), and a quote that cut it would be a partial instruction. Fixtures and
their URLs: jr/fixtures/doc_resolvers/adafruit/SOURCES.md."""
from __future__ import annotations

import re

from vendor_extractors.page_image import og_photo

_PRODUCT_PAGE_RE = re.compile(r"^https://www\.adafruit\.com/product/\d+/?$")
_MM = r"(\d+(?:\.\d+)?)\s*mm"
_DIMENSIONS_RES = (
    re.compile(rf"Product Dimensions:\s*{_MM}\s*[x×]\s*{_MM}(?:\s*[x×]\s*{_MM})?", re.I),
    re.compile(rf"Dimensions:\s*Overall length:\s*{_MM}\s*Width:\s*{_MM}(?:\s*Height:\s*{_MM})?", re.I),
)


def product_page_candidates(fm: dict) -> list[str]:
    """The adafruit product page the board record itself cites for the whole record (`field: '*'`) or for its
    dimensions, or [] when it cites none or several distinct ones (which one is this board would be a guess). A
    product link cited for one other field may be an accessory's page (a FeatherWing, a battery): never read."""
    urls = {s.get("url") for s in fm.get("sources") or []
            if isinstance(s, dict) and s.get("field") in ("*", "dimensions_mm")}
    pages = sorted(u for u in urls if isinstance(u, str) and _PRODUCT_PAGE_RE.match(u))
    return pages if len(pages) == 1 else []


def size_page_candidates(fm: dict) -> list[str]:
    """The page to size the board from: the product page it cites, else the one Learn guide it cites as its own (its
    product page is the one the guide names, located_product_page), else []."""
    guide = _cited_guide(fm)
    return product_page_candidates(fm) or ([f"https://learn.adafruit.com/{guide}"] if guide else [])


def located_product_page(raw: str, url: str) -> str | None:
    """The product page `url`'s page names as the board's: a product page is its own; a Learn guide names the one
    product it badges "Primary" (an accessory is "Featured"). None when it names none, or several (a board and its
    kit: which one is this board would be a guess)."""
    if _PRODUCT_PAGE_RE.match(url):
        return url
    found = set(_PRIMARY_PRODUCT_RE.findall(raw or ""))
    return found.pop() if len(found) == 1 else None


def extract_dimensions_mm(text: str) -> list[float] | None:
    """[length, width(, height)] in mm as the page's "Product Dimensions:" (or "Dimensions: Overall length: …
    Width: … Height: …") line states them; None when the page states none in millimetres (inches are never
    converted) or states two different sizes."""
    found = {tuple(float(n) for n in m.groups() if n is not None)
             for pattern in _DIMENSIONS_RES for m in pattern.finditer(text or "")}
    return list(found.pop()) if len(found) == 1 else None


_LEARN_RE = re.compile(r"^https://learn\.adafruit\.com/([a-z0-9-]+)(?:[/?#].*)?$")
# a Learn guide's product list: `<span class="primary-badge">Primary</span> <div> <a class="product-title" href=…>`
_PRIMARY_PRODUCT_RE = re.compile(r'<span class="primary-badge">Primary</span>\s*<div>\s*'
                                 r'<a class="product-title" href="(https://www\.adafruit\.com/product/\d+)"')
# the board's own guide: cited for the whole record or for the fields a guide states, never for one other field
# (a Learn guide cited for `display` or `io.power_out` may be an accessory's, a FeatherWing's)
_GUIDE_FIELDS = ("*", "getting_started", "download_mode")
# Everything under the "Enter ROM bootloader mode" heading (the UF2 bootloader is another mechanism) up to the
# sequence: hold one button, press and release Reset, release THAT button, as the page writes it.
_ROM_STEPS_RE = re.compile(
    r"Enter ROM bootloader mode\s+(?P<steps>(?:(?!Enter ROM bootloader mode|To enter).){0,600}?"
    r"To enter the bootloader:\s*Press and hold the (?P<button>[\w/]+) button down\.(?:(?!To enter).){0,200}?"
    r"Press and release the Reset button\.(?:(?!To enter).){0,200}?Now you can release the (?P=button) button)\.")


def factory_reset_candidates(fm: dict) -> list[str]:
    """The Factory Reset page of the one Learn guide the board record cites as its own (its getting_started, or a
    source for the whole record / getting_started / download_mode), or [] when it cites none or several distinct
    guides (which one is this board's would be a guess)."""
    guide = _cited_guide(fm)
    return [f"https://learn.adafruit.com/{guide}/factory-reset"] if guide else []


def _cited_guide(fm: dict) -> str | None:
    """The slug of the one Learn guide the board record cites as its own, or None (none, or several distinct)."""
    urls = [fm.get("getting_started")] + [s.get("url") for s in fm.get("sources") or []
                                          if isinstance(s, dict) and s.get("field") in _GUIDE_FIELDS]
    guides = {m.group(1) for u in urls if isinstance(u, str) and (m := _LEARN_RE.match(u))}
    return guides.pop() if len(guides) == 1 else None


def extract_download_mode(text: str) -> dict | None:
    """{"mode": "manual", "steps": <the page's ROM bootloader step, as written>}; None when the page states no
    complete sequence under an "Enter ROM bootloader mode" heading, or states two different ones."""
    found = {m.group("steps") for m in _ROM_STEPS_RE.finditer(text or "")}
    return {"mode": "manual", "steps": found.pop()} if len(found) == 1 else None


# The product page states its product image as og:image (`…/images/480x360/5300-06.jpg`), and its schema.org Product
# leads with the same file (`cdn-shop.adafruit.com//970x728/5300-06.jpg`). Some state an og:image with no file type
# (`…/480x360/5345-00`): it names no image file, so it is omitted (vendor_extractors.page_image.og_photo).
OWN = ("adafruit.com",)


def extract_photo(raw: str, page_url: str) -> dict | None:
    """{"photo": <the product page's one og:image>}, or None."""
    photo = og_photo(raw, page_url, OWN)
    return {"photo": photo} if photo else None
