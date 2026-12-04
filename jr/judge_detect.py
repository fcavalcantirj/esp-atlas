"""EspAtlas Jr — GUARD detection (jr/judge_detect.py; docs/DARK-FACTORY.md "When the judge moves: GUARD").

Pure functions over the daily series GUARD stores (jr/judge_store.py): no network, no clock. Everything a verdict rests
on is printed with it, thresholds included (jr/judge_thresholds.json).

  * level of a metric (clicks, engaged sessions): the last 7 days against the previous 7 AND against the same 7 days
    four weeks ago. WATCH/ALARM only when BOTH comparisons fall past the threshold; an ALARM also needs a base week of at
    least `min_base_7d` (below it the drop is reported as WATCH: at a few clicks a day a 20 % move is noise). UP when
    both rise past `up`. A missing day inside a window makes the metric INSUFFICIENT: never an alarm, the day is listed.
  * spikes, both directions: a day above `spike_high` x or below `spike_low` x its trailing 28-day median, reported on
    the FIRST day of a run (a step change is one event, not seven).
  * pages: a page with >= `page_alarm_min_clicks_28d` clicks over its 28 days before the last 7 whose last-7-day mean
    fell by >= `page_alarm_drop` of its 28-day mean.
  * indexed proxy (pages with >= 1 impression in 28 days; Search Console no longer reports indexed counts): ALARM at
    `indexed_alarm` against 7 days earlier. Status checks: ALARM at `uptime_fails_alarm` failures in a day.
  * ALIGN detection (docs/DARK-FACTORY.md ALIGN, A2b): pages whose top query (>= `align_min_impressions`) names
    something the slug and the title do not, case/hyphen/space-insensitive. The renamer is built the week this list is
    non-empty.
"""
from __future__ import annotations

import json
import re
import statistics
from datetime import date, timedelta
from pathlib import Path

THRESHOLDS = Path(__file__).resolve().parent / "judge_thresholds.json"
GENERIC = {"firmware", "flasher", "flash", "download", "esp", "esp32", "github", "install", "for", "the", "and", "on",
           "with", "a", "of", "to", "how", "web"}


def load_thresholds(path: Path = THRESHOLDS) -> dict:
    return json.loads(Path(path).read_text())


def _window(values: dict, end: date, days: int):
    xs = [values.get(end - timedelta(days=k)) for k in range(days)]
    return None if any(x is None for x in xs) else sum(xs)


def _level(vs_prev, vs_4w, base, th) -> str:
    if vs_prev is None or vs_4w is None:
        return "INSUFFICIENT"
    if vs_prev <= th["alarm"] and vs_4w <= th["alarm"]:
        return "ALARM" if base >= th["min_base_7d"] else "WATCH"
    if vs_prev <= th["watch"] and vs_4w <= th["watch"]:
        return "WATCH"
    if vs_prev >= th["up"] and vs_4w >= th["up"]:
        return "UP"
    return "OK"


def detect(series: dict, day: date, th: dict) -> dict:
    """`series`: {metric: [(date, value|None), ...]}. Returns levels, spikes, missing days and the thresholds used."""
    metrics, spikes, missing = {}, [], {}
    for metric, points in series.items():
        values = {d: v for d, v in points}
        week = _window(values, day, 7)
        prev = _window(values, day - timedelta(days=7), 7)
        four = _window(values, day - timedelta(days=28), 7)
        vs_prev = round(week / prev - 1, 4) if week is not None and prev else None
        vs_4w = round(week / four - 1, 4) if week is not None and four else None
        base = min(x for x in (prev, four) if x is not None) if (prev is not None or four is not None) else 0
        metrics[metric] = {"last7": week, "prev7": prev, "same7_4w_ago": four, "vs_prev": vs_prev, "vs_4w": vs_4w,
                           "level": _level(vs_prev, vs_4w, base, th)}
        gaps = [d.isoformat() for d in sorted(values) if values[d] is None and (day - d).days < 35]
        if gaps:
            missing[metric] = gaps
        for k in range(6, -1, -1):                       # the last 7 days, oldest first; a run reports its first day
            d = day - timedelta(days=k)
            direction = _spike_dir(values, d, th)
            if direction and direction != _spike_dir(values, d - timedelta(days=1), th):
                med = _median(values, d)
                spikes.append({"metric": metric, "day": d.isoformat(), "direction": direction, "value": values[d],
                               "median": med, "ratio": round(values[d] / med, 2)})
    order = {"ALARM": 3, "WATCH": 2}
    worst = max((order.get(m["level"], 0) for m in metrics.values()), default=0)
    level = {3: "ALARM", 2: "WATCH"}.get(worst, "OK")
    return {"day": day.isoformat(), "level": level, "metrics": metrics, "spikes": spikes, "missing": missing, "thresholds": th}


def _median(values: dict, d: date):
    trail = [values.get(d - timedelta(days=k)) for k in range(1, 29)]
    trail = [x for x in trail if x is not None]
    return statistics.median(trail) if len(trail) >= 20 else None


def _spike_dir(values: dict, d: date, th: dict):
    v, med = values.get(d), _median(values, d)
    if v is None or not med:
        return None
    if v > th["spike_high"] * med:
        return "up"
    if v < th["spike_low"] * med:
        return "down"
    return None


def page_alarms(pages: dict, day: date, th: dict) -> list[dict]:
    """`pages`: {path: {date: clicks}}. A page whose last-7-day mean fell >= the drop of its prior 28-day mean."""
    out = []
    for path, values in sorted(pages.items()):
        prior = [values.get(day - timedelta(days=k), 0) for k in range(7, 35)]
        last = [values.get(day - timedelta(days=k), 0) for k in range(0, 7)]
        if sum(prior) < th["page_alarm_min_clicks_28d"]:
            continue
        mean28, mean7 = sum(prior) / 28, sum(last) / 7
        if mean7 <= mean28 * (1 - th["page_alarm_drop"]):
            out.append({"page": path, "clicks_prior_28d": sum(prior), "mean_28d": round(mean28, 2), "mean_7d": round(mean7, 2)})
    return out


def indexed_alarm(today: int | None, week_ago: int | None, th: dict) -> dict:
    if not today or not week_ago:
        return {"level": "INSUFFICIENT", "today": today, "week_ago": week_ago}
    change = round(today / week_ago - 1, 4)
    return {"level": "ALARM" if change <= th["indexed_alarm"] else "OK", "today": today, "week_ago": week_ago, "change": change}


def uptime_alarm(checks: list[dict], th: dict) -> dict:
    fails = [c for c in checks or [] if not (200 <= int(c.get("status") or 0) < 400)]
    return {"level": "ALARM" if len(fails) >= th["uptime_fails_alarm"] else "OK", "fails": fails, "checked": len(checks or [])}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def align_mismatches(top_queries: dict, titles: dict, th: dict, other_records: set[str] | None = None) -> list[dict]:
    """`top_queries`: {path: (query, impressions)} for each page's top query over 28 days; `titles`: {path: title}.
    A page whose top query names a word that neither its slug nor its title carries, ignoring case, hyphens, spaces and
    generic words ("area 512" matches "Area512"). `kind` is "rename" (the renamer's work) or "other_record" when a
    missing word is another record's slug word (the query lands on the wrong page: a GROW/resolver matter, not ALIGN)."""
    others = other_records or set()
    out = []
    for path, (query, impressions) in sorted(top_queries.items()):
        if impressions < th["align_min_impressions"]:
            continue
        have_words = _words(path.rsplit("/", 1)[-1]) + _words(titles.get(path, ""))
        flat = "".join(have_words)
        q = _words(query)
        covered = set()
        for i, w in enumerate(q):
            if w in have_words or w in flat:
                covered.add(i)
            if i + 1 < len(q) and (w + q[i + 1]) in flat:
                covered |= {i, i + 1}
        missing = sorted({w for i, w in enumerate(q) if i not in covered and w not in GENERIC and len(w) > 1})
        if missing:
            kind = "other_record" if any(w in others for w in missing) else "rename"
            out.append({"page": path, "query": query, "impressions": impressions, "missing": missing,
                        "title": titles.get(path), "kind": kind})
    return out


def diagnose(moved_pages: list[str], changes: list[dict]) -> list[dict]:
    """Join the pages that moved with our own changes of the prior 14 days (`changes`: {sha, day, subject, paths, pages})."""
    suspects = []
    for c in changes:
        hit = sorted(set(moved_pages) & set(c.get("pages") or []))
        site_wide = any(p.startswith("apps/web/") for p in c.get("paths") or [])
        if hit or site_wide:
            suspects.append({"sha": c["sha"], "day": c["day"], "subject": c["subject"], "pages": hit, "site_wide": site_wide})
    return suspects


def verdict_line(result: dict) -> str:
    th = result["thresholds"]
    parts = [f"{m} {v['level']} (7 d {v['last7']} vs prev {_pct(v['vs_prev'])}, vs 4 w {_pct(v['vs_4w'])})"
             for m, v in result["metrics"].items()]
    rules = (f"WATCH {round(th['watch'] * 100)}%, ALARM {round(th['alarm'] * 100)}% (both comparisons), "
             f"spike >{th['spike_high']}x/<{th['spike_low']}x 28 d median, min base {th['min_base_7d']}/7d")
    return f"{result['day']} {result['level']}: " + "; ".join(parts) + f" · rules: {rules}"


def _pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:+.0f}%"
