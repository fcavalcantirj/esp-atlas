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
import re
import urllib.parse
from datetime import datetime
from pathlib import Path

import yaml

import demand_signal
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



# --- the zero-firmware board source (SPEC-espatlas-jr.md §3b) ----------------------------------------------------
DISCOVER = "discover"
DISCOVER_SWITCH = "JR_ADMIT_DISCOVER"
_PARTS_PAGE = re.compile(r"/parts/([^/?#]+)")


def _front(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    try:
        return yaml.safe_load(text.split("---", 2)[1]) or {}
    except yaml.YAMLError:
        return {}


def _impressions(root: Path, now: datetime) -> dict:
    """{board id: impressions} from the newest demand snapshot: items that resolve to the board plus its
    /parts/<id> page. {} without a snapshot (every board then ties at 0 and the order is by id)."""
    snap = demand_signal.load_latest(Path(root) / "docs" / "demand", now.strftime("%Y-%m-%d")) or {}
    out: dict = {}
    for it in snap.get("items") or []:
        b = ((it or {}).get("resolved") or {}).get("board")
        if b:
            out[b] = out.get(b, 0) + int((it or {}).get("impressions") or 0)
    for pg in snap.get("pages") or []:
        m = _PARTS_PAGE.search(str((pg or {}).get("page") or ""))
        if m:
            out[m.group(1)] = out.get(m.group(1), 0) + int((pg or {}).get("impressions") or 0)
    return out


def discover_boards(root, now: datetime) -> list[tuple[str, str]]:
    """[(board id, search name)] for every catalogued board no recipe in `root` uses, most impressions first,
    then by id. The search name is the board's `name` cut at its first `"` or `(`."""
    root = Path(root)
    used = set()
    for f in (root / "data" / "recipes").glob("*/recipe.md"):
        b = _front(f).get("board")
        if b:
            used.add(b)
    boards = []
    for f in (root / "data" / "boards").glob("*/*/board.md"):
        fm = _front(f)
        bid, name = fm.get("id"), re.split(r"[\"(]", str(fm.get("name") or ""), 1)[0].strip()
        if bid and name and bid not in used:
            boards.append((bid, name))
    imp = _impressions(root, now)
    return sorted(boards, key=lambda b: (-imp.get(b[0], 0), b[0]))


def discover_slot(now: datetime, boards: list) -> tuple[str, str] | None:
    """The (board id, name) the tick at `now` searches: hours since the epoch mod len(boards)."""
    return boards[int(now.timestamp() // 3600) % len(boards)] if boards else None


def _fetch_discover_impl(gh, now: datetime, root, src: dict) -> tuple[list[dict], str | None, str | None]:
    """(candidate entries, the board searched, error) from this tick's one search call. BudgetExceeded
    propagates; any other failure is ([], board, reason) and never raises."""
    pick = discover_slot(now, discover_boards(root, now))
    if pick is None:
        return [], None, None
    board, name = pick
    q = urllib.parse.quote(f'"{name}" {src["qualifiers"]}')
    try:
        p = gh("api", f"search/repositories?q={q}&sort=stars&order=desc&per_page={int(src['per_page'])}")
    except BudgetExceeded:
        raise
    except Exception as e:  # noqa: BLE001 — a failed search is named in the report, never a blind stage
        return [], board, f"{type(e).__name__}: {str(e)[:120]}"
    if getattr(p, "returncode", 1) != 0:
        return [], board, (getattr(p, "stderr", "") or "failed").strip()[:120]
    try:
        items = json.loads(p.stdout).get("items") or []
    except (ValueError, AttributeError) as e:
        return [], board, f"unreadable reply: {e}"[:120]
    out, seen = [], set()
    for it in items:
        full = (it or {}).get("full_name") or ""
        if "/" not in full or (it or {}).get("fork") or (it or {}).get("archived") or full.lower() in seen:
            continue
        seen.add(full.lower())
        out.append({"name": full.split("/", 1)[1], "github": f"https://github.com/{full}", "download": 0,
                    "source": f"{DISCOVER}:{board}"})
    return out, board, None


fetch_discover = _fetch_discover_impl
