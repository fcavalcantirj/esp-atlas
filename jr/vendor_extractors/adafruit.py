"""adafruit field extractors (resolver work resolver-997b68a379143d15090ef38a, 2026-11-29).

adafruit's Learn guide overview never states how to enter the ESP32-S2/S3 ROM bootloader; the guide's Factory Reset
page (`learn.adafruit.com/<guide>/factory-reset`) does, under "Step 2. Enter ROM bootloader mode": "To enter the
bootloader: Press and hold the BOOT/DFU button down. ... Press and release the Reset button. ... Now you can release
the BOOT/DFU button." Fixtures and their URLs: jr/fixtures/doc_resolvers/adafruit/SOURCES.md."""
from __future__ import annotations

import re

_LEARN_RE = re.compile(r"^https://learn\.adafruit\.com/([a-z0-9-]+)(?:[/?#].*)?$")
# the board's own guide: cited for the whole record or for the fields a guide states, never for one other field
# (a Learn guide cited for `display` or `io.power_out` may be an accessory's, a FeatherWing's)
_GUIDE_FIELDS = ("*", "getting_started", "download_mode")
# hold one button, press and release Reset, release THAT button: the ROM download sequence, as the page writes it
_ROM_STEPS_RE = re.compile(
    r"To enter the bootloader:\s*(Press and hold the (?P<button>[\w/]+) button down\.(?:(?!To enter).){0,200}?"
    r"Press and release the Reset button\.(?:(?!To enter).){0,200}?Now you can release the (?P=button) button)\.")
# the steps sit under the page's "Enter ROM bootloader mode" heading (the UF2 bootloader is another mechanism)
_ROM_CONTEXT = 600


def factory_reset_candidates(fm: dict) -> list[str]:
    """The Factory Reset page of the one Learn guide the board record cites as its own (its getting_started, or a
    source for the whole record / getting_started / download_mode), or [] when it cites none or several distinct
    guides (which one is this board's would be a guess)."""
    urls = [fm.get("getting_started")] + [s.get("url") for s in fm.get("sources") or []
                                          if isinstance(s, dict) and s.get("field") in _GUIDE_FIELDS]
    guides = {m.group(1) for u in urls if isinstance(u, str) and (m := _LEARN_RE.match(u))}
    return [f"https://learn.adafruit.com/{guides.pop()}/factory-reset"] if len(guides) == 1 else []


def extract_download_mode(text: str) -> dict | None:
    """{"mode": "manual", "steps": <the page's sequence, as written>} from the ROM bootloader steps; None when the
    page states no complete sequence under a ROM bootloader heading, or states two different ones."""
    text = text or ""
    found = {m.group(1) for m in _ROM_STEPS_RE.finditer(text)
             if "ROM bootloader" in text[max(0, m.start() - _ROM_CONTEXT):m.start()]}
    return {"mode": "manual", "steps": found.pop()} if len(found) == 1 else None
