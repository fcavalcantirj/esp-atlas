"""adafruit field extractors (resolver work resolver-997b68a379143d15090ef38a, 2026-11-29).

adafruit's Learn guide overview never states how to enter the ESP32-S2/S3 ROM bootloader; the guide's Factory Reset
page (`learn.adafruit.com/<guide>/factory-reset`) does, under "Step 2. Enter ROM bootloader mode": "... To enter the
bootloader: Press and hold the BOOT/DFU button down. ... Press and release the Reset button. ... Now you can release
the BOOT/DFU button." The whole step is quoted, heading to release: some boards state a precondition before the
sequence ("Turn on the On/Off switch ..."), and a quote that cut it would be a partial instruction. Fixtures and their URLs: jr/fixtures/doc_resolvers/adafruit/SOURCES.md."""
from __future__ import annotations

import re

_LEARN_RE = re.compile(r"^https://learn\.adafruit\.com/([a-z0-9-]+)(?:[/?#].*)?$")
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
    urls = [fm.get("getting_started")] + [s.get("url") for s in fm.get("sources") or []
                                          if isinstance(s, dict) and s.get("field") in _GUIDE_FIELDS]
    guides = {m.group(1) for u in urls if isinstance(u, str) and (m := _LEARN_RE.match(u))}
    return [f"https://learn.adafruit.com/{guides.pop()}/factory-reset"] if len(guides) == 1 else []


def extract_download_mode(text: str) -> dict | None:
    """{"mode": "manual", "steps": <the page's ROM bootloader step, as written>}; None when the page states no
    complete sequence under an "Enter ROM bootloader mode" heading, or states two different ones."""
    found = {m.group("steps") for m in _ROM_STEPS_RE.finditer(text or "")}
    return {"mode": "manual", "steps": found.pop()} if len(found) == 1 else None
