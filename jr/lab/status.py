"""The lab's segment of the daily Jr watch line: `lab: tested N, boots N, broken N, stranded N`."""
from __future__ import annotations

import json
from pathlib import Path


def line(repo: Path, state: dict | None) -> str:
    counts = {"boots": 0, "broken": 0}
    n = 0
    for p in sorted(Path(repo).glob("docs/lab/*/*/result.json")):
        try:
            s = json.loads(p.read_text(encoding="utf-8")).get("status")
        except (OSError, ValueError):
            continue
        n += 1
        if s in counts:
            counts[s] += 1
    stranded = "?" if state is None else str(len(state.get("stranded") or {}))
    return f"lab: tested {n}, boots {counts['boots']}, broken {counts['broken']}, stranded {stranded}"
