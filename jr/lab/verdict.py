"""The lab's verdict from one serial capture (jr/lab/verdict.py). Pure: text in, verdict out.

  boots          the ROM's 2nd-stage `entry 0x…` line, then the app speaking (the board's boot marker, or any app
                 output after the bootloader), with at most MAX_BOOT_RESETS `rst:` lines and no panic or image error;
  broken_signal  a boot loop (at least LOOP_RESETS `rst:` lines) or an image error the ROM/bootloader prints. Only a
                 signal: jr/lab/run.py calls it `broken` only after both parking canaries booted and a second flash
                 reproduced it (constraint 4 of the lab handover);
  inconclusive   anything else (silence, a panic without a loop, too little output, a required marker missing).

`boots` means booted, never "works". A capture jr/lab/run.py capped declares the `rst:` lines it cut on one line
(`cut_line`, right after its truncation marker); `judge` counts them, so a capped capture's resets are the board's,
and never counts the marker or that line as app output.

A composed Launcher app (SPEC-coverage-verification.md, amendment 2026-12-14) may take the USB port over and print
nothing on the lab's serial port. For it, when the capture alone is inconclusive and shows no panic, the USB lines the
lab writes into the log header decide (`judge_usb`): `boots` when the board's USB serial is back under a new
descriptor within USB_BOOT_SECONDS of the flash and stays enumerated for the whole window with 0 disconnects;
`broken_signal` at LOOP_RESETS re-enumerations or more; `inconclusive` otherwise. `usb_block` writes those lines and
`judge_usb` reads the first block back, so run.py and scripts/check_lab.py judge the same lines the same way: only a
block at USB_SAMPLE_SECONDS over the claimed window counts, and only its samples inside that window.
"""
from __future__ import annotations

import re
from decimal import ROUND_CEILING, Decimal

BOOTS, BROKEN_SIGNAL, INCONCLUSIVE = "boots", "broken_signal", "inconclusive"
MAX_BOOT_RESETS = 2
LOOP_RESETS = 5
RST = re.compile(r"(?m)^rst:0x[0-9a-f]+")
ENTRY = re.compile(r"(?m)^entry 0x[0-9a-f]+\s*$")
PANIC = ("Guru Meditation", "abort() was called", "Backtrace:", "panic'ed", "Stack smashing", "assert failed")
IMAGE_ERRORS = ("invalid magic byte", "No bootable app", "is not bootable", "Checksum failure", "image corrupt",
                "invalid header")
MIN_APP_CHARS = 16
CUT_RESETS = re.compile(r"(?m)^\[rst: lines cut by the lab: (\d+)\]$")
TRUNCATED = "\n[truncated by the lab]\n"
# the lab's own lines in a capped capture (its marker and its cut count): never the app's output after the bootloader
LAB_CUT = re.compile(re.escape(TRUNCATED) + r"(?:\[rst: lines cut by the lab: \d+\](?:\n|\Z))?")


def cut_line(n: int) -> str:
    """The line a capped capture carries for the `rst:` lines its cut part held and its kept lines do not."""
    return f"[rst: lines cut by the lab: {int(n)}]"


def judge(text: str, *, boot_marker: str | None = None, require_marker: bool = False) -> dict:
    text = text or ""
    resets = len(RST.findall(text)) + sum(int(n) for n in CUT_RESETS.findall(text))
    image_errors = [e for e in IMAGE_ERRORS if e in text]
    panics = [p for p in PANIC if p in text]
    if resets >= LOOP_RESETS or image_errors:
        return {"verdict": BROKEN_SIGNAL, "resets": resets,
                "reasons": [f"{resets} resets"] + [f"bootloader/app error: {e}" for e in image_errors]}
    if panics:
        return {"verdict": INCONCLUSIVE, "resets": resets, "reasons": [f"panic: {p}" for p in panics]}
    entries = list(ENTRY.finditer(text))
    after = LAB_CUT.sub("", text[entries[-1].end():]).strip() if entries else ""
    marker_seen = bool(boot_marker) and boot_marker in after
    if require_marker and not marker_seen:
        return {"verdict": INCONCLUSIVE, "resets": resets, "reasons": [f"boot marker {boot_marker!r} not seen"]}
    if entries and resets <= MAX_BOOT_RESETS and (marker_seen or len(after) >= MIN_APP_CHARS):
        why = f"boot marker {boot_marker!r} seen" if marker_seen else f"{len(after)} chars of app output after the bootloader"
        return {"verdict": BOOTS, "resets": resets, "reasons": [f"{resets} reset(s), {why}"]}
    return {"verdict": INCONCLUSIVE, "resets": resets,
            "reasons": ["no 2nd-stage bootloader entry line" if not entries else
                        f"{resets} resets and {len(after)} chars after the bootloader: not enough to call it booted"]}


# --- the USB lines of a composed item (amendment 2026-12-14) ------------------------------------------------------
USB_BOOT_SECONDS = 10
USB_SAMPLE_SECONDS = 1.0
CAPTURE_SEPARATOR = "\n# --- capture ---\n"
_DEV = r"(?:([0-9a-f]{4}):([0-9a-f]{4}) devnum (\d+)|absent)"
USB_BEFORE = re.compile(rf"^# usb before {_DEV}$")
USB_SAMPLES = re.compile(r"^# usb samples (\d+) every (\d+(?:\.\d+)?)s for (\d+)s$")
USB_SAMPLE = re.compile(rf"^# usb t=(\d+(?:\.\d+)?) {_DEV}$")


def _dev_text(dev) -> str:
    return "absent" if dev is None else f"{dev[0]}:{dev[1]} devnum {int(dev[2])}"


def _stamp(t) -> str:
    """Seconds rounded UP to the millisecond, shortest form (2.0, 10.04, 10.001): read back, a stamp is never
    earlier than its sample, so rounding cannot bring a sighting inside USB_BOOT_SECONDS."""
    ms = Decimal(float(t)).quantize(Decimal("0.001"), rounding=ROUND_CEILING)
    text = f"{ms:f}".rstrip("0")
    return text + "0" if text.endswith(".") else text


def usb_block(before, samples: list, *, every: float, window: int) -> list[str]:
    """The log header's USB lines: the board's USB device before the flash, then each sample (seconds since the
    flash, (vid, pid, devnum) or None when no device carries the board's serial). The count is declared, so nothing
    printed after the block can extend it."""
    return ([f"# usb before {_dev_text(before)}", f"# usb samples {len(samples)} every {every:.1f}s for {int(window)}s"]
            + [f"# usb t={_stamp(t)} {_dev_text(dev)}" for t, dev in samples])


def _parse_dev(m, at: int):
    return None if m.group(at) is None else (m.group(at), m.group(at + 1), int(m.group(at + 2)))


def split_usb(lines) -> tuple[list, list]:
    """(the usb block that opens `lines`, the lines after it): a block is its two header lines and its sample lines up
    to the declared count, ending at the first line that is not a sample. A block short of its count stays short (so
    judge_usb calls it malformed) and never takes a console line for a sample."""
    lines = list(lines or [])
    head = USB_SAMPLES.match(lines[1]) if len(lines) > 1 and USB_BEFORE.match(lines[0]) else None
    if head is None:
        return [], lines
    n, end = int(head.group(1)), 2
    while end < len(lines) and end - 2 < n and USB_SAMPLE.match(lines[end]):
        end += 1
    return lines[:end], lines[end:]


def judge_usb(lines, *, window: int | None = None) -> dict:
    """The USB rule over the FIRST usb block in `lines` (the log's header lines, or all of its first section). With
    `window` (the result's capture_seconds), a block declaring another window is no evidence for it."""
    def inconclusive(why):
        return {"verdict": INCONCLUSIVE, "reenumerations": 0, "reasons": [why]}
    lines = list(lines or [])
    at = next((i for i, ln in enumerate(lines) if ln.startswith("# usb before ")), None)
    if at is None:
        return inconclusive("no usb lines in the log")
    before_m = USB_BEFORE.match(lines[at])
    head = USB_SAMPLES.match(lines[at + 1]) if at + 1 < len(lines) else None
    if before_m is None or head is None:
        return inconclusive("usb lines malformed: no `usb before` / `usb samples` header")
    n, every, declared = int(head.group(1)), float(head.group(2)), int(head.group(3))
    window = declared if window is None else window
    if every != USB_SAMPLE_SECONDS or declared != window:
        return inconclusive(f"usb lines declare every {every:.1f}s for {declared}s, not the lab's "
                            f"{USB_SAMPLE_SECONDS:.1f}s for the {window}s capture")
    body = lines[at + 2:at + 2 + n]
    parsed = [USB_SAMPLE.match(ln) for ln in body]
    if len(body) != n or not all(parsed):
        return inconclusive(f"usb lines malformed: {n} samples declared, {sum(1 for m in parsed if m)} read")
    before = _parse_dev(before_m, 1)
    samples = [(t, dev) for t, dev in ((float(m.group(1)), _parse_dev(m, 2)) for m in parsed) if t <= window]
    reenum, prev = 0, before
    for _t, dev in samples:
        if dev is not None and (prev is None or prev[2] != dev[2]):
            reenum += 1
        prev = dev
    if reenum >= LOOP_RESETS:
        return {"verdict": BROKEN_SIGNAL, "reenumerations": reenum,
                "reasons": [f"{reenum} USB re-enumerations in {window} s"]}

    def out(why):
        return {"verdict": INCONCLUSIVE, "reenumerations": reenum, "reasons": [why]}
    if before is None:
        return out("no USB descriptor before the flash to compare with")
    first = next((i for i, (_t, dev) in enumerate(samples) if dev is not None and dev[:2] != before[:2]), None)
    if first is None:
        return out(f"the board's serial never showed up under a new descriptor (before: {before[0]}:{before[1]})")
    t0, dev0 = samples[first]
    if t0 > USB_BOOT_SECONDS:
        return out(f"first seen under {dev0[0]}:{dev0[1]} at {t0:.1f} s, later than {USB_BOOT_SECONDS} s after the flash")
    gaps = [t for t, dev in samples[first:] if dev != dev0]
    if gaps:
        return out(f"a disconnect at {gaps[0]:.1f} s after {dev0[0]}:{dev0[1]} enumerated at {t0:.1f} s")
    if samples[-1][0] < window - every:
        return out(f"the samples end at {samples[-1][0]:.1f} s, before the {window} s window")
    # 0 disconnects holds only where the device was watched: a hole in the sampling (the capture descheduled) may hide one
    times = [0.0] + [t for t, _dev in samples]
    gap, at = max((b - a, a) for a, b in zip(times, times[1:]))
    if gap > 2 * every:
        return out(f"a {gap:.1f} s gap in the usb samples from {at:.1f} s, more than twice the declared {every:.1f} s")
    return {"verdict": BOOTS, "reenumerations": reenum,
            "reasons": [f"the board's serial under {dev0[0]}:{dev0[1]} from {t0:.1f} s to the end of the {window} s "
                        f"window, 0 disconnects, {reenum} re-enumeration(s)"]}


def judge_with_usb(text: str, usb_lines, *, window: int | None = None) -> dict:
    """A composed item: the serial capture decides first (boots, broken signal, or a panic); otherwise the USB rule,
    whose re-enumeration count is then the result's `resets`."""
    v = judge(text)
    if v["verdict"] != INCONCLUSIVE or any(p in (text or "") for p in PANIC):
        return v
    u = judge_usb(usb_lines, window=window)
    if u["verdict"] == INCONCLUSIVE:
        return {**v, "reasons": v["reasons"] + u["reasons"]}
    return {"verdict": u["verdict"], "resets": u["reenumerations"], "reasons": u["reasons"]}
