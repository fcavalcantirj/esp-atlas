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
  6. write docs/lab/<board>/<recipe>/<run>.log (capped at LOG_CAP with a marker; the only log kept for that recipe
     and board) and result.json; delete every downloaded .bin, whatever happened.

Every effect (fetch, backup check, flash, port, reset, capture) is injected; RealEffects does them on the runner, with
the serial directory and the backup directory passed as JR_LAB_SERIAL_DIR / JR_LAB_BACKUP_DIR (no runner path in the
repo). `--dry-run` prints the plan and touches nothing.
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
_REDACT = (re.compile(rf'("[A-Za-z0-9_]*{SECRET_KEY}"\s*:\s*")([^"]*)(")', re.I),
           re.compile(rf'(\b[A-Za-z0-9_]*{SECRET_KEY}\s*=\s*)(\S+)', re.I),
           # unquoted `Password: value` / `PSK: value`: the rest of the line (a value may hold spaces)
           re.compile(rf'(\b[A-Za-z0-9_]*{SECRET_KEY}[ \t]*:[ \t]*)([^\s][^\n]*)', re.I),
           re.compile(r'(WIFI:[^\n]*?\bP:)([^;]*)(;)'))
TRUNCATED = b"\n[truncated by the lab at 64 KiB]\n"
FLASH_TIMEOUT = 300
PORT_WAIT_SECONDS = 10
CAPTURE_POLL = 0.5
FETCH_FAILED = "fetch failed: "


@dataclass
class Fetch:
    data: bytes | None
    hops: list = field(default_factory=list)
    reason: str | None = None


def redact(text: str) -> str:
    for rx in _REDACT:
        text = rx.sub(lambda m: m.group(1) + "[redacted]" + (m.group(3) if m.lastindex and m.lastindex >= 3 else ""), text)
    return text


class Lab:
    def __init__(self, entry: dict, *, effects, out: Path, work: Path, env: dict):
        self.b, self.fx, self.out, self.work, self.env = entry, effects, Path(out), Path(work), env
        self.chip = boards.chip_name(entry)
        self.port = entry["port_by_id"]

    # --- the checks before anything touches the board ------------------------------------------------------------
    def _image(self, url: str, sha: str) -> tuple[bytes | None, str]:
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

    def _flash_and_capture(self, path: Path) -> tuple[str | None, str]:
        rc, out = self.fx.flash(self.port, "0x0", str(path))
        if rc != 0:
            return None, f"flash: esptool exit {rc}: {str(out).strip()[-160:]}"
        if not self.fx.port_present(self.port):
            return self._boot()
        return self.fx.capture(self.port, self.b["capture_seconds"], self.b["baud"]), ""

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
        if item.get("offset") != "0x0":
            return done("refused", "the lab writes merged images at 0x0 only", refusal="item")
        if not self.fx.backup_ok(self.b["serial"], self.b["backup_sha256"]):
            return done("refused", "no full-flash backup with the listed sha256 for this board", refusal="board")
        self.work.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="lab-", dir=self.work))
        try:
            cand, why = self._image(item["asset_url"], item["sha256"])
            if cand is None:
                return done("refused", why, refusal="fetch" if why.startswith(FETCH_FAILED) else "item")
            park, why = self._image(self.b["parking"]["url"], self.b["parking"]["sha256"])
            if park is None:
                return done("refused", "parking image: " + why, refusal="board")
            cand_p, park_p = tmp / "candidate.bin", tmp / "parking.bin"
            cand_p.write_bytes(cand)
            park_p.write_bytes(park)
            del cand, park

            ok, why = self._canary(*self._boot())
            if not ok:
                return done("needs_operator", f"canary before: {why}")
            first, why_first = self._flash_and_capture(cand_p)
            after, why_after = self._flash_and_capture(park_p)
            if first is None:
                return done("needs_operator", f"candidate: {why_first}")
            v1 = verdict.judge(first)
            canary_after, why_after = self._canary(after, why_after)
            logs = [first]
            if v1["verdict"] == verdict.BOOTS:
                status = "boots"
            elif v1["verdict"] == verdict.BROKEN_SIGNAL and canary_after:
                second, _ = self._flash_and_capture(cand_p)
                after2, why2 = self._flash_and_capture(park_p)
                v2 = verdict.judge(second or "")
                logs.append(second or "")
                canary_after, why_after = self._canary(after2, why2)
                status = "broken" if v2["verdict"] == verdict.BROKEN_SIGNAL and canary_after else "inconclusive"
            else:
                status = "inconclusive"
            result = self._write(item, run_id, status, v1, logs)
            if not canary_after:
                result["operator"] = f"canary after: {why_after}"
            return done(status, "; ".join(v1["reasons"]), resets=v1["resets"], result=result)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)                  # never keep a .bin

    def _write(self, item: dict, run_id: str, status: str, v: dict, logs: list[str]) -> dict:
        d = self.out / "docs" / "lab" / self.b["board"] / item["recipe"]
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("*.log"):
            old.unlink()                                             # one latest log per (recipe, board)
        head = (f"# esp-atlas lab capture\n# recipe {item['recipe']} board {self.b['board']} serial {self.b['serial']}\n"
                f"# asset {item['asset_url']}\n# sha256 {item['sha256']}\n# run {run_id} status {status} "
                f"resets {v['resets']} capture {self.b['capture_seconds']}s\n").encode()
        body = head + "\n# --- capture ---\n".encode().join(redact(t).encode("utf-8", "replace") for t in logs)
        if len(body) > LOG_CAP:
            body = body[:LOG_CAP - len(TRUNCATED)] + TRUNCATED
        (d / f"{run_id}.log").write_bytes(body)
        result = {"recipe": item["recipe"], "board": self.b["board"], "board_serial": self.b["serial"],
                  "status": status, "version": item.get("version"), "asset_url": item["asset_url"],
                  "sha256": item["sha256"], "offset": item["offset"], "run": run_id, "log": f"{run_id}.log",
                  "capture_seconds": self.b["capture_seconds"], "resets": v["resets"],
                  "as_of": datetime.now(timezone.utc).date().isoformat()}
        (d / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        return result


class RealEffects:
    """The runner's effects. Paths come from the environment, never from the repo."""

    def __init__(self, env: dict, *, chip: str):
        if not chip:
            raise ValueError("RealEffects needs the board's esptool chip name (boards.chip_name(entry))")
        self.serial_dir = Path(env.get("JR_LAB_SERIAL_DIR") or "/dev/serial/by-id")
        self.backup_dir = Path(env["JR_LAB_BACKUP_DIR"]) if env.get("JR_LAB_BACKUP_DIR") else None
        self.chip = chip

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
            try:
                import serial
                serial.Serial(self._dev(port), 1200).close()
            except Exception:  # noqa: BLE001 — a failed touch is just the next ladder step
                pass
            time.sleep(2)
        return self.port_present(port)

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
                        buf += s.read(4096)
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
    fx = RealEffects(env, chip=boards.chip_name(entry))
    work = a.work or Path(tempfile.gettempdir()) / "jr-lab"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    res = Lab(entry, effects=fx, out=a.out, work=work, env=env).run_item(item, run_id=run_id)
    print(json.dumps(res, sort_keys=True))
    return 0 if res["verdict"] in ("boots", "broken", "inconclusive") else 1


if __name__ == "__main__":
    sys.exit(main())
