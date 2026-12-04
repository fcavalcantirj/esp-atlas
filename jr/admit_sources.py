"""EspAtlas Jr — the admit lane's candidate sources beyond the Launcher catalog (SPEC-espatlas-jr.md §3b).

The esp-web-tools manifest source: GitHub repositories that ship an esp-web-tools manifest (an in-browser
flash, the site's strongest rail), found by GitHub code search with the committed queries in
jr/admit_sources.json. Each tick reads ONE result page (one counted `gh` call); the UTC hour picks the
query and the page, so every page of every query is read once per cycle. A hit becomes a launcher-shaped
candidate entry carrying its source; jr/stage_admit.py decides it with the same guards and memory as a
launcher entry. Deterministic, no LLM, stdlib only.
"""
from __future__ import annotations

import json
import urllib.parse
from datetime import datetime
from pathlib import Path

from budget import BudgetExceeded

CONFIG = Path(__file__).resolve().parent / "admit_sources.json"
EWT = "ewt-manifest"
SWITCH = "JR_ADMIT_EWT"


def load(path: Path | None = None) -> dict:
    return json.loads(Path(path or CONFIG).read_text(encoding="utf-8"))


def slot(now: datetime, src: dict) -> tuple[str, int]:
    """(query id, page) for the tick at `now`: hours since the epoch mod (queries × max_pages)."""
    queries = src["queries"]
    s = int(now.timestamp() // 3600) % (len(queries) * int(src["max_pages"]))
    return queries[s % len(queries)]["id"], s // len(queries) + 1


def fetch_ewt(gh, now: datetime, src: dict) -> tuple[list[dict], str | None]:
    """(candidate entries, error) from this tick's one search page. BudgetExceeded propagates; any other
    failure is (`[]`, the reason) and never raises: the launcher lane runs on without this source."""
    qid, page = slot(now, src)
    q = next(x["q"] for x in src["queries"] if x["id"] == qid)
    path = f"search/code?q={urllib.parse.quote(q)}&per_page={int(src['per_page'])}&page={page}"
    try:
        p = gh("api", path)
    except BudgetExceeded:
        raise
    except Exception as e:  # noqa: BLE001 — a failed search is named in the report, never a blind stage
        return [], f"{type(e).__name__}: {str(e)[:120]}"
    if getattr(p, "returncode", 1) != 0:
        return [], (getattr(p, "stderr", "") or "failed").strip()[:120]
    try:
        items = json.loads(p.stdout).get("items") or []
    except (ValueError, AttributeError) as e:
        return [], f"unreadable reply: {e}"[:120]
    out, seen = [], set()
    for it in items:
        repo = (it or {}).get("repository") or {}
        full = repo.get("full_name") or ""
        if "/" not in full or repo.get("fork") or full.lower() in seen:
            continue
        seen.add(full.lower())
        out.append({"name": full.split("/", 1)[1], "github": f"https://github.com/{full}", "download": 0,
                    "source": f"{EWT}:{qid}"})
    return out, None


# --- the zero-firmware board source (RED stubs: the contract is jr/test_admit_discover.py) -------------------
def discover_boards(root, now):
    raise NotImplementedError


def discover_slot(now, boards):
    raise NotImplementedError


def _fetch_discover_impl(*a, **k):
    raise NotImplementedError


fetch_discover = _fetch_discover_impl
