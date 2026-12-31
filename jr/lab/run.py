"""EspAtlas Jr — the hardware lab runner (jr/lab/run.py). Human-only: it writes to real boards.

One item = (recipe, board, version, asset URL, sha256, offset). For a board listed in jr/lab_boards.json, in order:

  1. refuse unless: JR_LAB is not 0; the item's board is this board; the offset is 0x0 (a merged image); the URL and
     every redirect hop are on esp_atlas_core.flash's allowlist; the bytes (fetched under jr/safe_fetch's 16 MB cap)
     hash to the queued sha256; esp_image.validate_merged says it is a merged image for this board's chip whose
     partition table fits its flash; the board's full-flash backup exists on the runner and hashes to the listed
     sha256. The parking image passes the same checks. A refusal names what it blocks (`refusal`): `item` (these
     bytes fail a fixed check), `fetch` (the candidate did not download) or `board` (its backup or parking image);
  2. canary before: reset the board (the reset ladder) and capture: the parking image must boot with its marker, or
     the board needs an operator and nothing is flashed;
  3. flash the candidate at 0x0 (esptool resets after writing), capture `capture_seconds`, judge (jr/lab/verdict.py);
  4. flash the parking image back and capture: the canary after;
  5. a broken signal becomes `broken` only when both canaries booted AND a second flash of the candidate shows it
     again (then parking goes back once more); otherwise `inconclusive`. A lab failure is never a verdict;
  6. write docs/lab/<board>/<recipe>/<run>.log (the only log kept for that recipe and board) and result.json; delete
     every downloaded .bin, whatever happened. Each capture is judged as the log keeps it (`evidence`: redacted, with
     any panic or image error printed inside a secret kept; a console line reading as one of the log's own lines
     escaped; capped at CAPTURE_CAP with a marker, the count of `rst:` lines cut, and the cut part's lines the verdict
     reads), so main's check_lab re-judges the very text the verdict came from, and two capped captures always fit
     LOG_CAP.

A composed item (`compose: "parking"`: an app-only release on a board whose entry has `compose_apps`; SPEC-coverage-
verification.md, amendment 2026-12-14) is flashed as `parking[0:slot] + app` at 0x0, once esp_image.compose proves the
app fits the parking image's single app slot (the item's `offset`) and the whole is a merged image for the chip. Its
capture follows the board's USB serial wherever it re-enumerates, the USB device is sampled for the whole window, and
those samples go into the log header (verdict.usb_block) for the USB rule (verdict.judge_with_usb). Parking goes back
through the reset ladder when the board's by-id port is gone (`touch_1200` is aimed at the port carrying the board's
USB serial). The result names the parking image (`installed_with`); an item after which parking did not boot again
carries `operator`.

Every effect (fetch, backup check, flash, port, reset, capture, USB device) is injected; RealEffects does them on the
runner, with the serial directory, the backup directory and the sysfs USB root passed as JR_LAB_SERIAL_DIR /
JR_LAB_BACKUP_DIR / JR_LAB_USB_DIR (no runner path in the repo). `--dry-run` prints the plan and touches nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

JR = Path(__file__).resolve().parents[1]
REPO = JR.parent
for p in (str(JR), str(REPO / "apps" / "core" / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

import esp_image  # noqa: E402
from esp_atlas_core.flash import is_allowed_bin_url  # noqa: E402
from lab import boards, verdict  # noqa: E402

LOG_CAP = 64 * 1024
# The log is published in a public repo: a value a firmware prints under a secret-looking key is replaced before it
# is written (Bruce 1.17 dumps its config at boot, factory passwords included). Names (ssid) are kept.
SECRET_KEY = r"(?:pwd|pass|passwd|password|psk|secret|token|apikey|api_key|key)"
# A quoted value ends at its closing quote, on whatever line (a firmware may wrap it), which is left in place: a quote
# left open ends at the next quote, so the key that quote opens is redacted too. The lines it swallows keep what the
# verdict reads (`_redacted`).
_REDACT = (re.compile(rf'("[A-Za-z0-9_]*{SECRET_KEY}"\s*:\s*")([^"]*)', re.I),
           re.compile(rf'(\b[A-Za-z0-9_]*{SECRET_KEY}\s*=\s*)(\S+)', re.I),
           # unquoted `Password: value` / `PSK: value`: the rest of the line (a value may hold spaces)
           re.compile(rf'(\b[A-Za-z0-9_]*{SECRET_KEY}[ \t]*:[ \t]*)([^\s][^\n]*)', re.I),
           re.compile(r'(WIFI:[^\n]*?\bP:)([^;\n]*)(;|$)', re.M))
VERDICT_WORDS = verdict.PANIC + verdict.IMAGE_ERRORS
TRUNCATED = verdict.TRUNCATED.encode()
# Two captures and the header always fit LOG_CAP: 5 fixed lines, the `# composed` line and two usb blocks of at most
# 120 s (boards.py's capture_seconds cap) at one ~36-byte line a second stay under 12 KiB.
CAPTURE_CAP = 26 * 1024
# A capped capture keeps, after its marker and its cut count (verdict.cut_line), the cut part's lines the verdict reads
# (`_verdict_lines`): one line per panic or image error, the last bootloader entry line and the start of the app output
# after it, each clipped to KEPT_LINE_BYTES (with its escapes, under 2.6 KiB).
KEPT_LINE_BYTES = 160
KEPT_RESERVE = 3 * 1024
SEPARATOR_LINE = re.compile(r"(?m)^# --- capture ---$")
PRINTED_BY_BOARD = " [printed by the board]"
FLASH_TIMEOUT = 300
PORT_WAIT_SECONDS = 10
CAPTURE_POLL = 0.5
USB_SAMPLE_SECONDS = verdict.USB_SAMPLE_SECONDS
FETCH_FAILED = "fetch failed: "


@dataclass
class Fetch:
    data: bytes | None
    hops: list = field(default_factory=list)
    reason: str | None = None


def _redacted(m: re.Match) -> str:
    """A secret's value replaced, but every panic or image error that starts inside it kept verbatim: the verdict reads
    them, and a panic redacted away would let the USB rule call a crash `boots`. A word the value's end cuts is kept
    last, so it joins the rest of itself after the match. A value spanning lines keeps, each on its own line, the
    `rst:0x…` and bootloader `entry 0x…` lines it holds (hex only): the reset count and the last entry stay the
    board's."""
    start, end = m.start(2), m.end(2)
    found = sorted((i, " " + m.string[i:min(i + len(w), end)]) for w in VERDICT_WORDS
                   for i in [m.string.find(w, start)] if start <= i < end)
    lines = [(x.start(), f"\n{x.group(0).rstrip()}\n") for rx in (verdict.RST, verdict.ENTRY)
             for x in rx.finditer(m.string, start, end + 1) if x.start() < end]     # + 1: the quote ends its line
    return m.group(1) + "[redacted]" + "".join(t for _i, t in sorted(found + lines)) + \
        ((m.group(3) or "") if (m.lastindex or 0) >= 3 else "")


def redact(text: str) -> str:
    for rx in _REDACT:
        text = rx.sub(_redacted, text)
    return text


def _escape(text: str) -> str:
    """A console line that reads as one of the log's own lines (the capture separator, a cut count) marked as the
    board's: only the runner writes those."""
    for rx in (SEPARATOR_LINE, verdict.CUT_RESETS):
        text = rx.sub(lambda m: m.group(0) + PRINTED_BY_BOARD, text)
    return text


def _clip(line: str) -> str:
    return line.encode("utf-8", "replace")[:KEPT_LINE_BYTES].decode("utf-8", "ignore")


def _after_entry(rest: str) -> list[str]:
    """The cut part's last bootloader `entry 0x…` line and the app output after it, from its first non-blank character
    and clipped to KEPT_LINE_BYTES: `boots` reads them. Every kept line starts a line of the cut part (the first one
    gets a space when the output starts mid-line), so each `rst:` it holds is one the cut part holds; escaped again,
    so a clip never leaves a line reading as one of the log's own."""
    entries = list(verdict.ENTRY.finditer(rest))
    if not entries:
        return []
    start = entries[-1].start()
    eol = rest.find("\n", start)
    post = "" if eol < 0 else rest[eol + 1:]
    p = len(post) - len(post.lstrip())
    lead = "" if p == 0 or post[p - 1] == "\n" else " "
    after = _escape(_clip(lead + post[p:p + KEPT_LINE_BYTES]).rstrip("\n")) if post[p:] else ""
    return [_clip(rest[start:] if eol < 0 else rest[start:eol])] + ([after] if after else [])


def _verdict_lines(head: str, rest: str) -> list[str]:
    """The lines of a capture's cut part that the verdict reads and its kept head lacks: for each panic or image error
    the head does not name, its first line (from just before the words, after a `… ` that no line-anchored match can
    start), then the last bootloader entry and the output after it (`_after_entry`)."""
    missing = [s for s in VERDICT_WORDS if s not in head]
    kept = []
    for line in rest.split("\n"):
        for s in [s for s in missing if s in line]:
            if not any(s in k for k in kept):
                kept.append(_clip("… " + line[max(0, line.index(s) - 20):]))
            missing.remove(s)
    return kept + _after_entry(rest)


def evidence(text: str | None) -> str:
    """A capture as the log keeps it and the lab judges it: redacted, a console line that reads as one of the log's own
    escaped (`_escape`), and capped at CAPTURE_CAP bytes: its whole lines up to the cap, the marker, the count of the
    `rst:` lines cut (verdict.cut_line), then the cut part's lines the verdict reads (`_verdict_lines`), so a panic, an
    image error, a boot loop or a late boot past the cap still decides the verdict, with the board's reset count."""
    text = _escape(redact(text or ""))
    data = text.encode("utf-8", "replace")
    if len(data) <= CAPTURE_CAP:
        return text
    cut = data.rfind(b"\n", 0, CAPTURE_CAP - len(TRUNCATED) - KEPT_RESERVE) + 1
    head, rest = data[:cut].decode("utf-8", "ignore"), data[cut:].decode("utf-8", "ignore")
    kept = "".join(f"{ln}\n" for ln in _verdict_lines(head, rest))
    cut_resets = len(verdict.RST.findall(rest)) - len(verdict.RST.findall(kept))
    return head + TRUNCATED.decode() + verdict.cut_line(cut_resets) + "\n" + kept


class Lab:
    def __init__(self, entry: dict, *, effects, out: Path, work: Path, env: dict):
        self.b, self.fx, self.out, self.work, self.env = entry, effects, Path(out), Path(work), env
        self.chip = boards.chip_name(entry)
        self.port = entry["port_by_id"]

    # --- the checks before anything touches the board ------------------------------------------------------------
    def _image(self, url: str, sha: str, *, merged: bool = True) -> tuple[bytes | None, str]:
        if not is_allowed_bin_url(url):
            return None, f"{url} is not on an allowlisted https host"
        got = self.fx.fetch(url)
        if got.data is None:
            return None, f"{FETCH_FAILED}{got.reason}"
        off = [h for h in got.hops if not is_allowed_bin_url(h)]
        if off:
            return None, f"a redirect left the allowlisted hosts: {off[0]}"
        actual = hashlib.sha256(got.data).hexdigest()
        if actual != sha:
            return None, f"sha256 {actual} != queued {sha}"
        if not merged:
            return got.data, ""                                     # an app: esp_image.compose validates it in place
        v = esp_image.validate_merged(got.data, chip=self.chip, flash_bytes=self.b["flash_mb"] * 1024 * 1024)
        if v["status"] != esp_image.MERGED_TARGET:
            return None, "not a merged image for this board: " + "; ".join(v["reasons"])[:300]
        return got.data, ""

    # --- the board -------------------------------------------------------------------------------------------------
    def _boot(self) -> tuple[str | None, str]:
        """Reset through the ladder and capture: (text, "") or (None, the step that failed)."""
        for how in self.b["reset_ladder"]:
            if self.fx.reset(self.port, how):
                return self.fx.capture(self.port, self.b["capture_seconds"], self.b["baud"]), ""
        return None, f"reset: the board did not come back after {' -> '.join(self.b['reset_ladder'])}"

    def _flash_and_capture(self, path: Path, reserve=None) -> tuple[str | None, str]:
        """`reserve` (service.canary_ok's hourly restore) is called as the flash starts and once it returns."""
        if reserve:
            reserve()
        rc, out = self.fx.flash(self.port, "0x0", str(path))
        if reserve:
            reserve()
        if rc != 0:
            return None, f"flash: esptool exit {rc}: {str(out).strip()[-160:]}"
        if not self.fx.port_present(self.port):
            return self._boot()
        return self.fx.capture(self.port, self.b["capture_seconds"], self.b["baud"]), ""

    def _flash_and_capture_app(self, path: Path) -> tuple[str | None, list, str]:
        """A composed image: flash, then capture from the board's USB serial wherever it re-enumerates, with the USB
        device sampled for the whole window; (text, the log's USB lines, "") or (None, [], why)."""
        before = self.fx.usb(self.b["serial"])
        rc, out = self.fx.flash(self.port, "0x0", str(path))
        if rc != 0:
            return None, [], f"flash: esptool exit {rc}: {str(out).strip()[-160:]}"
        text, samples = self.fx.capture_app(self.b["serial"], self.b["capture_seconds"], self.b["baud"])
        return text, verdict.usb_block(before, samples, every=USB_SAMPLE_SECONDS, window=self.b["capture_seconds"]), ""

    def _restore(self, path: Path, reserve=None) -> tuple[str | None, str]:
        """Parking back. A board whose by-id port is gone (an app took the USB over) walks its reset ladder first."""
        ladder = self.b["reset_ladder"]
        if not self.fx.port_present(self.port) and not any(self.fx.reset(self.port, how) for how in ladder):
            return None, f"restore: the board's port did not come back after {' -> '.join(self.b['reset_ladder'])}"
        return self._flash_and_capture(path, reserve)

    def _canary(self, text: str | None, why: str = "") -> tuple[bool, str]:
        """(the parking image booted, why not): the step that failed, named."""
        if text is None:
            return False, why or "reset: no capture"
        if not text.strip():
            return False, f"capture: 0 chars in {self.b['capture_seconds']} s (is the port held in reset?)"
        p = self.b["parking"]
        v = verdict.judge(text, boot_marker=p.get("boot_marker"), require_marker=bool(p.get("boot_marker")))
        if v["verdict"] == verdict.BOOTS:
            return True, ""
        if v["verdict"] == verdict.BROKEN_SIGNAL:
            return False, f"parking image broken: {'; '.join(v['reasons'])[:160]}"
        return False, f"{'; '.join(v['reasons'])[:160]} ({len(text)} chars captured)"

    # --- one item -----------------------------------------------------------------------------------------------------
    def run_item(self, item: dict, *, run_id: str) -> dict:
        def done(v: str, reason: str = "", **extra) -> dict:
            return {"verdict": v, "reason": reason, "recipe": item.get("recipe"), "board": self.b["board"], **extra}
        if str(self.env.get("JR_LAB", "")).strip() == "0":
            return done("refused", "JR_LAB=0")
        if item.get("board") != self.b["board"]:
            return done("refused", f"item is for {item.get('board')}, not this board ({self.b['board']})",
                        refusal="item")
        compose = item.get("compose")
        if compose not in (None, "parking"):
            return done("refused", f"unknown compose {compose!r}: the lab composes into the parking image only",
                        refusal="item")
        if compose and self.b.get("compose_apps") is not True:
            return done("refused", "this board's entry does not opt in to app images (compose_apps)", refusal="item")
        if not compose and item.get("offset") != "0x0":
            return done("refused", "the lab writes merged images at 0x0 only", refusal="item")
        if not self.fx.backup_ok(self.b["serial"], self.b["backup_sha256"]):
            return done("refused", "no full-flash backup with the listed sha256 for this board", refusal="board")
        self.work.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="lab-", dir=self.work))
        try:
            cand, why = self._image(item["asset_url"], item["sha256"], merged=not compose)
            if cand is None:
                return done("refused", why, refusal="fetch" if why.startswith(FETCH_FAILED) else "item")
            park, why = self._image(self.b["parking"]["url"], self.b["parking"]["sha256"])
            if park is None:
                return done("refused", "parking image: " + why, refusal="board")
            head = []
            if compose:
                c = esp_image.compose(park, cand, chip=self.chip, flash_bytes=self.b["flash_mb"] * 1024 * 1024)
                if c["status"] != esp_image.MERGED_TARGET:
                    return done("refused", "composed image: " + "; ".join(c["reasons"])[:300], refusal="item")
                if f"{c['slot']:#x}" != item.get("offset"):
                    return done("refused", f"the parking image's app slot is {c['slot']:#x}, the item says "
                                           f"{item.get('offset')}", refusal="item")
                head = [f"# composed parking {self.b['parking']['url']} sha256 {self.b['parking']['sha256']} "
                        f"slot {c['slot']:#x} size {c['size']:#x} composed_sha256 {c['sha256']}"]
                cand = c["data"]
            cand_p, park_p = tmp / "candidate.bin", tmp / "parking.bin"
            cand_p.write_bytes(cand)
            park_p.write_bytes(park)
            del cand, park

            def candidate() -> tuple[str | None, list, str]:
                if compose:
                    return self._flash_and_capture_app(cand_p)
                text, why_c = self._flash_and_capture(cand_p)
                return text, [], why_c

            def judged(text: str, usb: list) -> dict:
                window = self.b["capture_seconds"]
                return verdict.judge_with_usb(text, usb, window=window) if compose else verdict.judge(text)

            ok, why = self._canary(*self._boot())
            if not ok:
                return done("needs_operator", f"canary before: {why}")
            first, usb1, why_first = candidate()
            after, why_after = self._restore(park_p)
            canary_after, why_after = self._canary(after, why_after)
            operator = {} if canary_after else {"operator": f"canary after: {why_after}"}
            if first is None:
                return done("needs_operator", f"candidate: {why_first}", **operator)
            first = evidence(first)
            v1 = judged(first, usb1)
            logs = [first]
            if v1["verdict"] == verdict.BOOTS:
                status = "boots"
            elif v1["verdict"] == verdict.BROKEN_SIGNAL and canary_after:
                second, usb2, _ = candidate()
                second = evidence(second)
                after2, why2 = self._restore(park_p)
                v2 = judged(second, usb2)
                logs.append("\n".join(usb2 + [second]))
                canary_after, why_after = self._canary(after2, why2)
                operator = {} if canary_after else {"operator": f"canary after: {why_after}"}
                status = "broken" if v2["verdict"] == verdict.BROKEN_SIGNAL and canary_after else "inconclusive"
            else:
                status = "inconclusive"
            extra = {"installed_with": {"url": self.b["parking"]["url"], "sha256": self.b["parking"]["sha256"]}} \
                if compose else {}
            result = self._write(item, run_id, status, v1, logs, header=head + usb1, extra=extra)
            result.update(operator)
            return done(status, "; ".join(v1["reasons"]), resets=v1["resets"], result=result, **operator)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)                  # never keep a .bin

    def _write(self, item: dict, run_id: str, status: str, v: dict, logs: list[str], *, header: list | None = None,
               extra: dict | None = None) -> dict:
        d = self.out / "docs" / "lab" / self.b["board"] / item["recipe"]
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("*.log"):
            old.unlink()                                             # one latest log per (recipe, board)
        head = (f"# esp-atlas lab capture\n# recipe {item['recipe']} board {self.b['board']} serial {self.b['serial']}\n"
                f"# asset {item['asset_url']}\n# sha256 {item['sha256']}\n# run {run_id} status {status} "
                f"resets {v['resets']} capture {self.b['capture_seconds']}s\n"
                + "".join(f"{ln}\n" for ln in header or [])).encode()     # a composed item's lines, before any capture
        body = head + verdict.CAPTURE_SEPARATOR.encode().join(t.encode("utf-8", "replace") for t in logs)
        if len(body) > LOG_CAP:                                      # never with two capped captures (CAPTURE_CAP)
            body = body[:LOG_CAP - len(TRUNCATED)] + TRUNCATED
        (d / f"{run_id}.log").write_bytes(body)
        result = {"recipe": item["recipe"], "board": self.b["board"], "board_serial": self.b["serial"],
                  "status": status, "version": item.get("version"), "asset_url": item["asset_url"],
                  "sha256": item["sha256"], "offset": item["offset"], "run": run_id, "log": f"{run_id}.log",
                  "capture_seconds": self.b["capture_seconds"], "resets": v["resets"],
                  "as_of": datetime.now(timezone.utc).date().isoformat(), **(extra or {})}
        (d / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        return result


def _read_by(s, end: float) -> bytes:
    """One serial read that returns by `end` (monotonic): its timeout is cut to what is left of the window, so bytes the
    board sends after the window are never read into it."""
    left = end - time.monotonic()
    if left <= 0:
        return b""
    if s.timeout is None or s.timeout > left:
        s.timeout = left
    return s.read(4096)


class RealEffects:
    """The runner's effects. Paths come from the environment, never from the repo."""

    def __init__(self, env: dict, *, chip: str, serial: str | None = None):
        if not chip:
            raise ValueError("RealEffects needs the board's esptool chip name (boards.chip_name(entry))")
        self.serial_dir = Path(env.get("JR_LAB_SERIAL_DIR") or "/dev/serial/by-id")
        self.backup_dir = Path(env["JR_LAB_BACKUP_DIR"]) if env.get("JR_LAB_BACKUP_DIR") else None
        self.usb_dir = Path(env.get("JR_LAB_USB_DIR") or "/sys/bus/usb/devices")
        self.chip, self.serial = chip, serial
        self.flashed_at = None                                       # monotonic time the last flash returned

    def _dev(self, port: str) -> str:
        return str(self.serial_dir / port)

    def fetch(self, url: str) -> Fetch:
        import safe_fetch
        got = safe_fetch.fetch_capped(url)
        return Fetch(data=got.data, hops=list(got.hops), reason=got.reason)

    def backup_ok(self, serial: str, sha: str) -> bool:
        if self.backup_dir is None:
            return False
        f = self.backup_dir / (serial.replace(":", "") + ".bin")
        return f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest() == sha

    def _esptool(self, port: str, *args: str) -> int:
        cmd = [sys.executable, "-m", "esptool", "--chip", self.chip, "--port", self._dev(port), *args]
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=FLASH_TIMEOUT).returncode
        except subprocess.TimeoutExpired:
            return 124

    def flash(self, port: str, offset: str, path: str) -> tuple[int, str]:
        rc = self._esptool(port, "--baud", "921600", "--before", "default-reset", "--after", "hard-reset",
                           "write-flash", offset, path)
        self.flashed_at = time.monotonic()                           # esptool's hard reset: the app starts here
        return rc, ""

    def port_present(self, port: str) -> bool:
        deadline = time.monotonic() + PORT_WAIT_SECONDS
        while time.monotonic() < deadline:
            if os.path.exists(self._dev(port)):
                return True
            time.sleep(0.5)
        return False

    def reset(self, port: str, how: str) -> bool:
        if how == "esptool_hard_reset":
            # an esptool call that failed is not a reset (first live run, 2026-11-30: rc 2 was read as success)
            if not self.port_present(port) or self._esptool(port, "--after", "hard-reset", "chip-id") != 0:
                return False
        elif how == "touch_1200":
            # aimed at the port that carries the board's USB serial now: after an app took the USB over, its own CDC
            # port (the spike, 2026-12-14: GLIDE's port at 1200 baud, DTR/RTS released, ROM download mode within 4 s)
            name = (self.port_by_serial(self.serial) if self.serial else None) or port
            try:
                import serial
                s = serial.Serial()
                s.port, s.baudrate = self._dev(name), 1200
                s.dtr = False
                s.rts = False
                s.open()
                s.close()
            except Exception:  # noqa: BLE001 — EPROTO as the board resets mid-call is the touch done; else next step
                pass
            time.sleep(2)
        return self.port_present(port)

    @staticmethod
    def _hex(text: str) -> str:
        return re.sub(r"[^0-9a-f]", "", str(text).lower())

    def usb(self, serial: str) -> tuple[str, str, int] | None:
        """(idVendor, idProduct, devnum) of the USB device whose sysfs serial, hex digits only, is the board's."""
        want = self._hex(serial)
        try:
            devices = sorted(self.usb_dir.iterdir())
        except OSError:
            return None
        for d in devices:
            try:
                if want and self._hex((d / "serial").read_text().strip()) == want:
                    return ((d / "idVendor").read_text().strip().lower(), (d / "idProduct").read_text().strip().lower(),
                            int((d / "devnum").read_text().strip()))
            except (OSError, ValueError):
                continue
        return None

    def port_by_serial(self, serial: str) -> str | None:
        """The name under the serial directory whose USB serial (udev's `usb-<vendor>_<model>_<serial>-ifNN`), hex
        digits only, is the board's: the JTAG spells it with colons, an app without."""
        want = self._hex(serial)
        try:
            names = sorted(p.name for p in self.serial_dir.iterdir())
        except OSError:
            return None
        for name in names:
            m = re.match(r"^usb-.+_([^_]+)-if\d+(?:-port\d+)?$", name)
            if want and m and self._hex(m.group(1)) == want:
                return name
        return None

    def capture_app(self, serial: str, seconds: int, baud: int) -> tuple[str, list]:
        """The capture of a composed image: read from whichever port carries the board's USB serial (reopened as it
        re-enumerates), and sample its USB device every USB_SAMPLE_SECONDS from the flash to the window's end. The
        clock starts when the flash returned (`flashed_at`), not when this call began: a runner descheduled in
        between stamps its samples that much later, never inside USB_BOOT_SECONDS."""
        import serial as pyserial
        start = time.monotonic() if self.flashed_at is None else self.flashed_at
        self.flashed_at = None
        buf, samples, nxt, s = bytearray(), [], USB_SAMPLE_SECONDS, None
        while True:
            now = time.monotonic() - start
            if nxt <= now <= seconds:                                # a late wake-up past the window is no sample of it
                dev = self.usb(serial)
                at = time.monotonic() - start                        # stamped once read: never earlier than it saw
                if at <= seconds:
                    samples.append((at, dev))
                nxt += USB_SAMPLE_SECONDS
            if now >= seconds:
                break
            if s is None:
                name = self.port_by_serial(serial)
                if name:
                    try:
                        s = pyserial.Serial()
                        s.port, s.baudrate, s.timeout = self._dev(name), baud, CAPTURE_POLL or 0.01
                        s.dtr = False
                        s.rts = False
                        s.open()
                    except Exception:  # noqa: BLE001 — not there yet: try again at the next poll
                        s = None
                if s is None:
                    time.sleep(CAPTURE_POLL)
                    continue
            try:
                buf += _read_by(s, start + seconds)
            except Exception:  # noqa: BLE001 — it re-enumerated: reopen by serial
                try:
                    s.close()
                except Exception:  # noqa: BLE001
                    pass
                s = None
        if s is not None:
            try:
                s.close()
            except Exception:  # noqa: BLE001
                pass
        return buf.decode("utf-8", "replace"), samples

    def capture(self, port: str, seconds: int, baud: int) -> str:
        import serial
        end, buf = time.monotonic() + seconds, bytearray()
        while time.monotonic() < end:
            try:
                # DTR and RTS released BEFORE open: pyserial asserts both by default, and on the ESP32-S3's
                # USB-serial-JTAG that holds the chip in reset (first live run, 2026-11-30: 0 chars captured while the
                # board printed its marker 11 times in 15 s)
                s = serial.Serial()
                s.port, s.baudrate, s.timeout = self._dev(port), baud, CAPTURE_POLL or 0.01
                s.dtr = False
                s.rts = False
                s.open()
                try:
                    while time.monotonic() < end:
                        buf += _read_by(s, end)
                finally:
                    s.close()
            except Exception:  # noqa: BLE001 — USB-serial-JTAG re-enumerates on reset: reopen until the window ends
                time.sleep(CAPTURE_POLL)
        return buf.decode("utf-8", "replace")


def main(argv=None, env=None) -> int:
    env = dict(os.environ if env is None else env)
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--boards", type=Path, default=boards.PATH)
    ap.add_argument("--serial", required=True)
    ap.add_argument("--recipe", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--asset-url", required=True)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--offset", default="0x0")
    ap.add_argument("--out", type=Path, required=True, help="the clone the result and log are written into")
    ap.add_argument("--work", type=Path, default=None, help="scratch dir for downloads (emptied after each item)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        doc = boards.load(a.boards)
    except (OSError, ValueError) as e:
        print(f"lab: {a.boards}: {e}", file=sys.stderr)
        return 2
    entry = boards.find(doc, a.serial)
    if entry is None:
        print(f"lab: serial {a.serial} is not listed in {a.boards.name}: never flashed", file=sys.stderr)
        return 2
    item = {"recipe": a.recipe, "board": entry["board"], "version": a.version, "asset_url": a.asset_url,
            "sha256": a.sha256.lower(), "offset": a.offset}
    if a.dry_run:
        print("DRY RUN: nothing fetched, flashed or written")
        print(f"board   {entry['board']} ({entry['soc']}, {entry['flash_mb']} MB) serial {entry['serial']} "
              f"port {entry['port_by_id']}")
        print(f"item    {a.recipe} v{a.version} {a.asset_url} sha256 {item['sha256']} at {a.offset}")
        print(f"plan    refuse-checks -> canary (parking {entry['parking']['url']}) -> flash -> capture "
              f"{entry['capture_seconds']}s @ {entry['baud']} -> parking back + canary -> "
              f"docs/lab/{entry['board']}/{a.recipe}/<run>.log + result.json")
        print(f"ladder  {' -> '.join(entry['reset_ladder'])} -> needs_operator")
        return 0
    fx = RealEffects(env, chip=boards.chip_name(entry), serial=entry["serial"])
    work = a.work or Path(tempfile.gettempdir()) / "jr-lab"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    res = Lab(entry, effects=fx, out=a.out, work=work, env=env).run_item(item, run_id=run_id)
    print(json.dumps(res, sort_keys=True))
    return 0 if res["verdict"] in ("boots", "broken", "inconclusive") else 1


if __name__ == "__main__":
    sys.exit(main())
