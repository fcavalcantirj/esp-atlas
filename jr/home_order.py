"""The order of the home's 12 firmware cards (site-360 leftovers S2b, owner rule 2026-11-30).

8 slots by search demand and 4 by GitHub stars, each kind excluding what is already placed, interleaved
search, search, stars so both kinds sit above the fold on a phone:

- **search**: GSC page impressions of `/firmware/<id>` over the 28-day window of the latest committed demand
  snapshot (`docs/demand/<date>.json`, written daily by jr/demand.py); ties by stars, then id. A snapshot older than
  7 days, or one whose GSC pull failed, is no demand: then all 12 slots go by stars.
- **stars**: the runtime counts the site shows (the `runtime-popularity` branch's popularity.json, refreshed
  hourly), falling back to the records' cited `popularity.stars` when that file can't be read.

Only firmware that at least one recipe names is placed (a card must lead somewhere). The tick writes
`docs/telemetry/home-order.json` once a week (`maybe_write`); every slot names its source and its number. The web
build copies the file and orders the cards by it, falling back to the API's star order when it is absent.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from pathlib import Path

import yaml

RELPATH = "docs/telemetry/home-order.json"
SLOTS = 12
SEARCH_SLOTS = 8
PATTERN = ("search", "search", "stars")
WEEK_DAYS = 7
STALE_DAYS = 7
RUNTIME_URL = "https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/runtime-popularity/popularity.json"
SNAPSHOT_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")
FIRMWARE_PAGE = re.compile(r"^/firmware/([^/?#]+)/?$")


def blend(impressions: dict | None, stars: dict, eligible: set) -> list[dict]:
    """The 12 slots. `impressions` None = no usable search demand (all by stars)."""
    star = lambda fid: stars.get(fid) or 0                                    # noqa: E731
    search = []
    if impressions:
        ranked = sorted((f for f in eligible if (impressions.get(f) or 0) > 0),
                        key=lambda f: (-impressions[f], -star(f), f))
        search = [{"id": f, "source": "search", "value": impressions[f]} for f in ranked[:SEARCH_SLOTS]]
    taken = {s["id"] for s in search}
    by_stars = [{"id": f, "source": "stars", "value": star(f)}
                for f in sorted((f for f in eligible if f not in taken), key=lambda f: (-star(f), f))]
    queues = {"search": list(search), "stars": by_stars}
    slots, i = [], 0
    while len(slots) < SLOTS and (queues["search"] or queues["stars"]):
        want = PATTERN[i % len(PATTERN)]
        other = "stars" if want == "search" else "search"
        queue = queues[want] if queues[want] else queues[other]
        slots.append(queue.pop(0))
        i += 1
    return slots


def _date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def read_demand(root: Path, today: str) -> tuple[dict | None, dict | None]:
    """(firmware id -> impressions, {snapshot, window}) from the latest snapshot, or (None, None) when none is fresh."""
    d = root / "docs" / "demand"
    names = sorted(p.name for p in d.iterdir() if SNAPSHOT_NAME.match(p.name)) if d.is_dir() else []
    if not names:
        return None, None
    latest = names[-1]
    if (_date(today) - _date(latest[:10])).days > STALE_DAYS:
        return None, None
    doc = json.loads((d / latest).read_text(encoding="utf-8"))
    if not doc.get("gsc_pull_ok"):
        return None, None
    imps: dict = {}
    for row in doc.get("pages") or []:
        m = FIRMWARE_PAGE.match(str(row.get("page") or ""))
        if m:
            imps[m.group(1)] = imps.get(m.group(1), 0) + int(row.get("impressions") or 0)
    return imps, {"snapshot": latest[:10], "window": doc.get("window")}


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    return yaml.safe_load(text.split("---", 2)[1]) or {}


def _fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "esp-atlas-jr"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()


def read_stars(root: Path, fetch=_fetch) -> tuple[dict, str]:
    """({firmware id: stars}, "runtime" | "records")."""
    try:
        records = json.loads(fetch(RUNTIME_URL)).get("records") or {}
        stars = {fid: int(r["stars"]) for fid, r in records.items() if isinstance(r, dict) and r.get("stars") is not None}
        if stars:
            return stars, "runtime"
    except Exception:  # noqa: BLE001 — the records' cited stars are the fallback
        pass
    stars = {}
    for md in sorted((root / "data" / "firmware").glob("*/firmware.md")):
        value = ((_frontmatter(md).get("popularity") or {}).get("stars"))
        if value is not None:
            stars[md.parent.name] = int(value)
    return stars, "records"


def read_eligible(root: Path) -> set:
    return {fm["firmware"] for md in (root / "data" / "recipes").glob("*/recipe.md")
            if (fm := _frontmatter(md)).get("firmware")}


def due(root: Path, today: str) -> bool:
    path = root / RELPATH
    try:
        generated = json.loads(path.read_text(encoding="utf-8"))["generated"]
        return (_date(today) - _date(generated)).days >= WEEK_DAYS
    except Exception:  # noqa: BLE001 — missing or unreadable: write it
        return True


def maybe_write(root: Path, today: str, *, stars=read_stars, eligible=read_eligible) -> str | None:
    """Write the order when a week has passed; the written path (for the tick's commit), else None."""
    if not due(root, today):
        return None
    imps, demand = read_demand(root, today)
    star_map, stars_from = stars(root)
    doc = {"version": 1, "generated": today, "demand": demand, "stars_from": stars_from,
           "slots": blend(imps, star_map, eligible(root))}
    path = root / RELPATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return RELPATH
