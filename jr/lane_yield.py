"""EspAtlas Jr — the lane yield wire (jr/lane_yield.py; docs/DARK-FACTORY.md §③ DECIDE and §⑥ MEASURE).

The outcome loop (jr/outcomes.py) measures every shipped change against Search Console; this module turns its newest
cohort file into one weekly row per lane in docs/telemetry/lane-yield.jsonl (git-tracked, read by every tick), and
gives the allocator the share of the hourly units COMPLETE (backfill) should get against GROW (firmware), in proportion
to the impressions each lane's pages earned at 14 days, with a floor so no lane starves and a cap so no lane runs alone.

  * yield of a lane = (14-day impressions of the pages it ADDED + the difference-in-differences effect at 14 days of the
    pages it MODIFIED) / those pages, over the mature cohorts of the trailing weeks. A modified cohort whose control was
    too thin (no effect) is not counted; an immature window is not counted.
  * the split waits until BOTH COMPLETE and GROW have a row: until then the gauge split stands, unchanged.

Deterministic: the same two committed files (this ledger, the gauge) give the same split. The per-tick production
ledger docs/telemetry/yield.jsonl (jr/yield_ledger.py) is a different file with a different shape and is untouched.
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

RELPATH = "docs/telemetry/lane-yield.jsonl"
TRAILING_WEEKS = 8           # cohorts of the last 8 ISO weeks feed a row
FLOOR_SHARE = 1 / 6          # COMPLETE's share never below this (1 of 6 hourly units): no lane starves
CAP_SHARE = 2 / 3            # nor above this (4 of 6): no lane runs alone
LANES = {"tick": "grow", "backfill": "complete", "align": "align", "demand": "demand", "person": "person"}


def _monday(week: str) -> date:
    year, w = week.split("-W")
    return date.fromisocalendar(int(year), int(w), 1)


def iso_week(day: date) -> str:
    y, w, _ = day.isocalendar()
    return f"{y}-W{w:02d}"


def week_rows(cohorts: list[dict], week: str, source: str, trailing_weeks: int = TRAILING_WEEKS) -> list[dict]:
    """One row per lane for `week` from the outcome loop's cohorts (mature 14-day windows of the trailing weeks)."""
    end = _monday(week)
    acc: dict[str, dict] = {}
    for c in cohorts or []:
        w = (c.get("windows") or {})
        w14 = w.get("14") or w.get(14) or {}
        if not w14.get("mature"):
            continue
        age = (end - _monday(c["week"])).days
        if not (0 <= age < trailing_weeks * 7):
            continue
        if c.get("kind") == "added":
            gained = w14.get("post")
        else:
            gained = w14.get("effect")
        if gained is None:
            continue
        lane = LANES.get(c.get("lane"), c.get("lane"))
        a = acc.setdefault(lane, {"pages": 0, "impressions_14d": 0.0, "cohorts": 0})
        a["pages"] += int(c.get("pages") or 0)
        a["impressions_14d"] += float(gained)
        a["cohorts"] += 1
    rows = []
    for lane in sorted(acc):
        a = acc[lane]
        if a["pages"] <= 0:
            continue
        imp = round(a["impressions_14d"], 1)
        rows.append({"week": week, "lane": lane, "pages": a["pages"], "impressions_14d": imp,
                     "per_page": round(a["impressions_14d"] / a["pages"], 2), "cohorts": a["cohorts"], "source": source})
    return rows


def read_rows(path: Path) -> list[dict]:
    try:
        text = Path(path).read_text()
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("week") and row.get("lane"):
            out.append(row)
    return out


def append_week(path: Path, rows: list[dict]) -> int:
    """Append the rows whose (week, lane) is not in the file yet; returns how many were written."""
    have = {(r["week"], r["lane"]) for r in read_rows(path)}
    new = [r for r in rows if (r["week"], r["lane"]) not in have]
    if new:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            for r in new:
                f.write(json.dumps(r, sort_keys=True) + "\n")
    return len(new)


def latest(rows: list[dict]) -> dict[str, dict]:
    """{lane: row} of the newest week in the ledger."""
    if not rows:
        return {}
    newest = max(r["week"] for r in rows)
    return {r["lane"]: r for r in rows if r["week"] == newest}


def backfill_share(latest_rows: dict[str, dict]) -> float | None:
    """COMPLETE's share of the hourly units, in proportion to its yield against GROW's, clamped to [FLOOR, CAP]; None
    (the gauge split stands) until both lanes have a row."""
    c, g = latest_rows.get("complete"), latest_rows.get("grow")
    if not c or not g:
        return None
    cy, gy = max(0.0, float(c["per_page"])), max(0.0, float(g["per_page"]))
    share = 0.5 if cy + gy == 0 else cy / (cy + gy)
    return min(CAP_SHARE, max(FLOOR_SHARE, share))


def report(latest_rows: dict[str, dict], share: float | None) -> str:
    """The inputs of the decision, for the tick report; empty when the ledger has no row yet."""
    if not latest_rows:
        return ""
    week = next(iter(latest_rows.values()))["week"]
    parts = [f"{lane} {r['per_page']}/page ({r['pages']} pages)" for lane, r in sorted(latest_rows.items())
             if lane in ("complete", "grow")]
    head = f"lane yield {week} (14 d impressions): " + (", ".join(parts) or "no grow/complete row")
    if share is None:
        return head + " → gauge split (COMPLETE and GROW both need a row)"
    return head + f" → backfill share {round(share, 3)}"


def state_dir() -> Path:
    return Path(os.environ.get("JR_STATE_DIR", Path.home() / ".local" / "state" / "espatlas-jr"))


def pending_rows(ledger: Path, outcomes_dir: Path, today: date) -> list[dict]:
    """This ISO week's rows from the newest outcomes-*.json in the runner's state dir, if the ledger lacks them."""
    week = iso_week(today)
    if any(r["week"] == week for r in read_rows(ledger)):
        return []
    files = sorted(Path(outcomes_dir).glob("outcomes-*.json"))
    if not files:
        return []
    newest = files[-1]
    try:
        cohorts = json.loads(newest.read_text())
    except (OSError, ValueError):
        return []
    return week_rows(cohorts, week, newest.name)
