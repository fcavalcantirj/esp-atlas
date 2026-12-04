"""Per-vendor FIELD sources for the board backfill (jr/board_backfill.py).

A vendor's doc resolver (jr/board_doc_resolvers.py) names the one page that grounds the flash fields; some fields
live on another vendor page (adafruit states a board's size on its product page, never in its Learn guide,
and how to enter the ROM bootloader on its Learn guide's Factory Reset page, never on the guide's overview).
A field source names, for one vendor × field, the page to read (derived from the board's own cited sources,
never a free guess) and the pure extractor over that page's visible text. Cite-or-omit: an extractor returns a
value only when the page states it, and the backfill cites the page it read."""
from __future__ import annotations

from typing import Callable, NamedTuple

from vendor_extractors import adafruit


class FieldSource(NamedTuple):
    name: str                                 # the source's name in a board's field_reasons
    candidates: Callable[[dict], list[str]]   # the board's frontmatter -> the page urls to try, best first
    extract: Callable[[str], object]          # the page's visible text -> the stated value, or None


FIELD_SOURCES: dict[str, dict[str, FieldSource]] = {
    "adafruit": {
        "dimensions_mm": FieldSource("product_page", adafruit.product_page_candidates,
                                     adafruit.extract_dimensions_mm),
        "download_mode": FieldSource("learn_factory_reset", adafruit.factory_reset_candidates,
                                     adafruit.extract_download_mode),
    },
}
