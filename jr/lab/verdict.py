"""The lab's verdict from one serial capture (jr/lab/verdict.py). Pure: text in, verdict out.

  boots          the ROM's 2nd-stage `entry 0x…` line, then the app speaking (the board's boot marker, or any app
                 output after the bootloader), with at most MAX_BOOT_RESETS `rst:` lines and no panic or image error;
  broken_signal  a boot loop (at least LOOP_RESETS `rst:` lines) or an image error the ROM/bootloader prints. Only a
                 signal: jr/lab/run.py calls it `broken` only after both parking canaries booted and a second flash
                 reproduced it (constraint 4 of the lab handover);
  inconclusive   anything else (silence, a panic without a loop, too little output, a required marker missing).

`boots` means booted, never "works".
"""
from __future__ import annotations

import re

BOOTS, BROKEN_SIGNAL, INCONCLUSIVE = "boots", "broken_signal", "inconclusive"
MAX_BOOT_RESETS = 2
LOOP_RESETS = 5
RST = re.compile(r"(?m)^rst:0x[0-9a-f]+")
ENTRY = re.compile(r"(?m)^entry 0x[0-9a-f]+\s*$")
PANIC = ("Guru Meditation", "abort() was called", "Backtrace:", "panic'ed", "Stack smashing", "assert failed")
IMAGE_ERRORS = ("invalid magic byte", "No bootable app", "is not bootable", "Checksum failure", "image corrupt",
                "invalid header")
MIN_APP_CHARS = 16


def judge(text: str, *, boot_marker: str | None = None, require_marker: bool = False) -> dict:
    text = text or ""
    resets = len(RST.findall(text))
    image_errors = [e for e in IMAGE_ERRORS if e in text]
    panics = [p for p in PANIC if p in text]
    if resets >= LOOP_RESETS or image_errors:
        return {"verdict": BROKEN_SIGNAL, "resets": resets,
                "reasons": [f"{resets} resets"] + [f"bootloader/app error: {e}" for e in image_errors]}
    if panics:
        return {"verdict": INCONCLUSIVE, "resets": resets, "reasons": [f"panic: {p}" for p in panics]}
    entries = list(ENTRY.finditer(text))
    after = text[entries[-1].end():].strip() if entries else ""
    marker_seen = bool(boot_marker) and boot_marker in after
    if require_marker and not marker_seen:
        return {"verdict": INCONCLUSIVE, "resets": resets, "reasons": [f"boot marker {boot_marker!r} not seen"]}
    if entries and resets <= MAX_BOOT_RESETS and (marker_seen or len(after) >= MIN_APP_CHARS):
        why = f"boot marker {boot_marker!r} seen" if marker_seen else f"{len(after)} chars of app output after the bootloader"
        return {"verdict": BOOTS, "resets": resets, "reasons": [f"{resets} reset(s), {why}"]}
    return {"verdict": INCONCLUSIVE, "resets": resets,
            "reasons": ["no 2nd-stage bootloader entry line" if not entries else
                        f"{resets} resets and {len(after)} chars after the bootloader: not enough to call it booted"]}
