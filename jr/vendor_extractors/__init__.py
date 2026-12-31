"""Per-vendor FIELD sources for the board backfill (jr/board_backfill.py).

A vendor's doc resolver (jr/board_doc_resolvers.py) names the one page that grounds the flash fields; some fields
live on another vendor page (adafruit states a board's size on its product page, never in its Learn guide,
and how to enter the ROM bootloader on its Learn guide's Factory Reset page, never on the guide's overview).
A field source names, for one vendor × field, the page to read (derived from the board's own cited sources,
never a free guess) and the pure extractor over that page's visible text, or over its raw HTML (`html=True`: an
image is stated in tags, not in text). Cite-or-omit: an extractor returns a value only when the page states it, and
the backfill cites the page it read. `images` is grounded only here (2026-12-04): its photo comes from the one page
the board cites for the whole record (SPEC-vendor-image-grounding.md "Cited-page photo resolver")."""
from __future__ import annotations

from typing import Callable, NamedTuple

from vendor_extractors import adafruit, dfrobot, lilygo, lolin, m5stack, sparkfun


class FieldSource(NamedTuple):
    name: str                                 # the source's name in a board's field_reasons
    candidates: Callable[[dict], list[str]]   # the board's frontmatter -> the page urls to try, best first
    extract: Callable[..., object]            # the page's visible text -> the stated value, or None
    html: bool = False                        # extract(raw_html, page_url) instead of extract(visible_text)
    # (raw_html, url) of the candidate read -> the page that states the field: itself, or the one it names (a Learn
    # guide names its board's product page), or None when it names no one page. That page is the one read and cited.
    locate: Callable[[str, str], str | None] | None = None


FIELD_SOURCES: dict[str, dict[str, FieldSource]] = {
    "adafruit": {
        "dimensions_mm": FieldSource("product_page", adafruit.size_page_candidates,
                                     adafruit.extract_dimensions_mm, locate=adafruit.located_product_page),
        "download_mode": FieldSource("learn_factory_reset", adafruit.factory_reset_candidates,
                                     adafruit.extract_download_mode),
        "images": FieldSource("product_page", adafruit.product_page_candidates, adafruit.extract_photo, html=True),
    },
    "dfrobot": {
        "download_mode": FieldSource("wiki_page", dfrobot.wiki_page_candidates, dfrobot.extract_download_mode,
                                     html=True),
        "images": FieldSource("wiki_page", dfrobot.wiki_page_candidates, dfrobot.extract_photo, html=True),
    },
    "lilygo": {
        "download_mode": FieldSource("wiki_page", lilygo.wiki_page_candidates, lilygo.extract_download_mode, html=True),
        "images": FieldSource("product_page", lilygo.product_page_candidates, lilygo.extract_photo, html=True),
    },
    "lolin": {
        "download_mode": FieldSource("doc_page", lolin.doc_page_candidates, lolin.extract_download_mode, html=True,
                                     locate=lolin.located_tutorial),
        "images": FieldSource("doc_page", lolin.doc_page_candidates, lolin.extract_photo, html=True),
    },
    "m5stack": {
        "dimensions_mm": FieldSource("doc_page", m5stack.dimensions_page_candidates, m5stack.extract_dimensions_mm,
                                     html=True),
        "download_mode": FieldSource("doc_page", m5stack.download_mode_page_candidates, m5stack.extract_download_mode,
                                     html=True),
        "images": FieldSource("doc_page", m5stack.doc_page_candidates, m5stack.extract_photo, html=True),
    },
    "sparkfun": {
        "images": FieldSource("product_page", sparkfun.product_page_candidates, sparkfun.extract_photo, html=True),
    },
}

# Per-vendor extractors over the vendor DOC page itself (the page jr/board_doc_resolvers.py resolves, raw html), for a
# field the shared extractor omits there: their value is a vendor value like the shared one's, corroborated (G3) and
# cited to that page. m5stack × usb_serial: demand work resolver-4159ba53d429e79a2ec02bf0.
VENDOR_DOC_EXTRACTORS: dict[str, dict[str, Callable[[str], object]]] = {
    "m5stack": {"usb_serial": m5stack.extract_usb_serial},
}
