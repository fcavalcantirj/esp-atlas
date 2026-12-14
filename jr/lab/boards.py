"""jr/lab_boards.json: the ONLY boards the lab may flash (human-only; the author writes the entries).

Each entry: the USB serial the OS shows, the catalog board id (its board.md must exist and name the same SoC), the
flash size, the by-id port name (resolved under the serial directory the runner passes, never a path in the repo),
the sha256 of the one-time full flash backup kept on the runner, the parking image (allowlisted https URL, sha256,
offset 0x0, the boot marker its canary waits for), the reset ladder, the baud rate and the capture length.

`compose_apps: true` (optional) lets the lab test app-only releases composed into the parking image's app slot
(SPEC-coverage-verification.md, amendment 2026-12-14): a person's consent to the strand risk on that board. An entry
that opts in must list `touch_1200` in its reset ladder, the rung that brings the board back after an app takes its
USB port over.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PATH = REPO / "jr" / "lab_boards.json"
LADDER = ("esptool_hard_reset", "touch_1200")
HEX64 = re.compile(r"[0-9a-f]{64}")


def chip_name(entry: dict) -> str:
    """esptool's name for the board's SoC: esp32-s3 -> esp32s3."""
    return entry["soc"].replace("-", "")


def _catalog_soc(board_id: str) -> str | None:
    for md in (REPO / "data" / "boards").glob(f"*/{board_id}/board.md"):
        m = re.search(r"(?m)^soc:\s*(\S+)", md.read_text(encoding="utf-8"))
        return m.group(1) if m else None
    return None


def _check(e: dict) -> None:
    if not isinstance(e, dict):
        raise ValueError(f"not a board entry: {e!r}")
    for k in ("serial", "board", "soc", "port_by_id"):
        if not isinstance(e.get(k), str) or not e[k]:
            raise ValueError(f"{k} missing")
    if "/" in e["port_by_id"]:
        raise ValueError("port_by_id is a name under the serial directory, not a path")
    soc = _catalog_soc(e["board"])
    if soc is None:
        raise ValueError(f"board {e['board']!r} is not in the catalog")
    if soc != e["soc"]:
        raise ValueError(f"board {e['board']} is {soc} in the catalog, the entry says {e['soc']}")
    if not isinstance(e.get("flash_mb"), int) or e["flash_mb"] <= 0:
        raise ValueError("flash_mb must be a positive integer")
    if not HEX64.fullmatch(str(e.get("backup_sha256", ""))):
        raise ValueError("backup_sha256 must be 64 lowercase hex characters")
    park = e.get("parking") or {}
    if not str(park.get("url", "")).startswith("https://") or not HEX64.fullmatch(str(park.get("sha256", ""))) \
            or park.get("offset") != "0x0":
        raise ValueError("parking needs an https url, a sha256 and offset 0x0")
    from esp_atlas_core.flash import is_allowed_bin_url
    if not is_allowed_bin_url(park["url"]):
        raise ValueError("parking url is not on an allowlisted host")
    if not e.get("reset_ladder") or any(s not in LADDER for s in e["reset_ladder"]):
        raise ValueError(f"reset_ladder steps must come from {LADDER}")
    if not isinstance(e.get("compose_apps", False), bool):
        raise ValueError("compose_apps must be true or false")
    if e.get("compose_apps") and "touch_1200" not in e["reset_ladder"]:
        raise ValueError("compose_apps needs touch_1200 in the reset ladder (the recovery after an app's USB takeover)")
    if not isinstance(e.get("baud"), int) or not isinstance(e.get("capture_seconds"), int) \
            or not 5 <= e["capture_seconds"] <= 120:
        raise ValueError("baud must be an integer and capture_seconds 5..120")


def load(path: Path | None = None) -> dict:
    doc = json.loads(Path(path or PATH).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("boards"), list):
        raise ValueError("lab_boards.json needs a `boards` list")
    for e in doc["boards"]:
        _check(e)
    serials = [e["serial"] for e in doc["boards"]]
    if len(set(serials)) != len(serials):
        raise ValueError("a serial is listed twice")
    return doc


def find(doc: dict, serial: str) -> dict | None:
    return next((e for e in doc["boards"] if e["serial"] == serial), None)
