"""The lab's one-time operator nudge (jr/lab/nudge.py). A hermes `no_agent` job on the runner runs it and delivers its
stdout (Telegram); it prints one line per board that became stranded since the last nudge, and nothing otherwise.
A board an item left without its parking image (service.UNRESTORED) is told the person's one step: the service writes
the parking image back itself once the board is in download mode."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

UNRESTORED = "left the board without its parking image"     # service.UNRESTORED (this runs as a script: no import)
SELF_RESTORE = ("hold G0 while plugging the board in; the lab writes its parking image back within the hour; if the "
                "board is not back then, unplug it and plug it in once more")


def lines(state: dict, boards: dict) -> list[str]:
    by_serial = {b["serial"]: b for b in boards.get("boards") or []}
    nudged = state.setdefault("nudged", {})
    out = []
    for serial, since in sorted((state.get("stranded") or {}).items()):
        if nudged.get(serial) == since:
            continue
        b = by_serial.get(serial, {"board": "?"})
        why = (state.get("stranded_why") or {}).get(serial)
        step = (f"To bring it back: {SELF_RESTORE}." if UNRESTORED in str(why or "") else
                "Replug it or restore what is named; the lab resumes by itself once its full-flash backup and "
                "parking firmware check out and the parking firmware boots again.")
        out.append(f"LAB needs a hand: {b['board']} (serial {serial}) stopped at {since}" + (f": {why}" if why else "")
                   + ". " + step)
        nudged[serial] = since
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--state", type=Path, required=True)
    ap.add_argument("--boards", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        state = json.loads(a.state.read_text(encoding="utf-8"))
        stranded = state.get("stranded") or {}
    except (OSError, ValueError):
        return 0
    seen_path = a.state.with_name("lab-nudged.json")                 # its own file: the service owns the state file
    try:
        nudged = json.loads(seen_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        nudged = {}
    st = {"stranded": stranded, "stranded_why": state.get("stranded_why") or {}, "nudged": nudged}
    for ln in lines(st, json.loads(a.boards.read_text(encoding="utf-8"))):
        print(ln)
    seen_path.write_text(json.dumps(st["nudged"], indent=1, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
