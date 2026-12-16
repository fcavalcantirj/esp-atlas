"""EspAtlas Jr — GUARD store, report and act (jr/judge_store.py; docs/DARK-FACTORY.md "When the judge moves: GUARD").

    python3 jr/judge_store.py snapshot            # daily (jr-telemetry): the day's measures -> <state>/judge-<date>.json
    python3 jr/judge_store.py daily [--dry-run]   # 20:00Z: detection + diagnosis + act + report (ledger room, Telegram)
    python3 jr/judge_store.py weekly [--dry-run]  # Sunday: 8 weekly curves, the week's changes, winners and losers,
                                                  # then the 360 (jr/report_360.py) as a second message

Store: Search Console (site daily for 63 days, top 300 pages and queries over 28 days, each page's clicks per day and its
top query), GA4 (engaged sessions, users and flash opens per day with China and Singapore excluded, engaged sessions
per landing page), the indexed proxy (pages with >= 1 impression in 28 days) and the status of the home and the pages
that matter. All through jr/telemetry.py's existing client (telemetry._ex), never a second one. The tick copies each
day's file into docs/telemetry/judge/ (git is the time series). Detection is jr/judge_detect.py; thresholds are
jr/judge_thresholds.json and are printed with every verdict.

Act, only what can be proven and undone: an ALARM freezes the ALIGN lane for the day (<state>/align-freeze-<date>.json,
read by the ALIGN stage when it exists) and lists the ALIGN changes in the window to revert (none exist yet). Records are
never removed by a drop; a WATCH only reports.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import judge_detect as jd

REPO = Path(__file__).resolve().parent.parent
# The judge jobs run in the composio venv (`@COMPOSIO_PYTHON@ jr/judge_store.py <cmd>`), which has no esp_atlas_core and no
# PYTHONPATH: the repo's core goes on the path here, as jr/data_completion.py does (2026-12-05: `daily` crashed without it)
_CORE_SRC = REPO / "apps" / "core" / "src"
if str(_CORE_SRC) not in sys.path:
    sys.path.insert(0, str(_CORE_SRC))
RELDIR = "docs/telemetry/judge"
SITE_URL = "https://esp-atlas.com"
FLASH_EVENT = "flash_open"
SEARCH_EVENT = "search_submit"                       # the ask box (apps/web/lib/use-explorer.ts); S2 in docs/DARK-FACTORY.md
RESEARCH_QUEUE = REPO / "docs" / "demand" / "research-queue.json"
STATUS_TOP_PAGES = 10
EXCLUDED_COUNTRIES = ["China", "Singapore"]          # automation, not an audience (memory of the 2026-11-28 360)


def state_dir() -> Path:
    return Path(os.environ.get("JR_STATE_DIR", Path.home() / ".local" / "state" / "espatlas-jr"))


def operator_state_dir() -> Path | None:
    """The operator's state dir (JR_OPERATOR_STATE_DIR), where the operator's jobs write the files the weekly 360's lab,
    self-heal and LLM lines read (lab.json, heal-incidents.json, model-lanes.json); None when unset: the judge's own."""
    value = os.environ.get("JR_OPERATOR_STATE_DIR")
    return Path(value) if value else None


def _gsc(ex, site: str, start: date, end: date, dims: list, limit: int) -> list:
    data = ex("GOOGLE_SEARCH_CONSOLE_SEARCH_ANALYTICS_QUERY", {"siteUrl": site, "startDate": start.isoformat(),
              "endDate": end.isoformat(), "dimensions": dims, "rowLimit": limit, "dataState": "final"}) or {}
    return data.get("rows") or []


def _ga4(ex, prop: str, start: date, end: date, dims: list, metrics: list, event: str | None = None) -> list:
    not_cn = {"notExpression": {"filter": {"fieldName": "country", "inListFilter": {"values": EXCLUDED_COUNTRIES}}}}
    flt = not_cn if event is None else {"andGroup": {"expressions": [
        not_cn, {"filter": {"fieldName": "eventName", "stringFilter": {"value": event}}}]}}
    data = ex("GOOGLE_ANALYTICS_RUN_REPORT", {"property": prop, "dateRanges": [{"startDate": start.isoformat(),
              "endDate": end.isoformat()}], "dimensions": [{"name": d} for d in dims],
              "metrics": [{"name": m} for m in metrics], "dimensionFilter": flt, "limit": 10000}) or {}
    return data.get("rows") or []


def _path(url: str) -> str:
    p = re.sub(r"^https?://[^/]+", "", url or "") or "/"
    return p[:-1] if p != "/" and p.endswith("/") else p


def _ga_date(v: str) -> str:
    return f"{v[:4]}-{v[4:6]}-{v[6:]}"


def status_checks(paths: list[str], fetch=None) -> list[dict]:
    """GET each page; status and <title>. A transport error is status 0 (a failure)."""
    def default(url):
        req = urllib.request.Request(url, headers={"User-Agent": "esp-atlas-guard"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read(200_000).decode("utf-8", "replace")
    fetch = fetch or default
    out = []
    for p in paths:
        try:
            status, html = fetch(SITE_URL + p)
        except urllib.error.HTTPError as e:
            status, html = e.code, ""
        except Exception:  # noqa: BLE001 — a failed check is data, not a crash
            status, html = 0, ""
        m = re.search(r"<title>([^<]*)</title>", html or "")
        out.append({"url": p, "status": int(status), "title": m.group(1) if m else None})
    return out


def site_search(ex, prop: str, start: date, end: date, research_queue: Path | None = None) -> dict:
    """S2 (2026-12-05): the ask box's `search_submit` events in the window, how many carried a term (the site
    sends `q` only for a known public model token, so "(not set)" is a withheld term, not a broken wire), and
    the open GA4-sourced candidates in the zero-result research queue (jr/research_queue.py)."""
    rows = _ga4(ex, prop, start, end, ["customEvent:q"], ["eventCount"], event=SEARCH_EVENT)
    count = lambda r: int(r["metricValues"][0]["value"])
    queue = (_load(research_queue or RESEARCH_QUEUE) or {}).get("candidates") or {}
    return {"events_28d": sum(count(r) for r in rows),
            "with_term_28d": sum(count(r) for r in rows if r["dimensionValues"][0]["value"] != "(not set)"),
            "zero_result_queue": sum(1 for c in queue.values() if isinstance(c, dict)
                                     and str(c.get("source") or "").startswith("ga4") and c.get("status") != "closed")}


def catalog_pages(repo: Path = REPO) -> list[str]:
    """S5 (2026-12-05): every catalog page, /parts/<id> for each board, module and chip and /firmware/<id> for each
    firmware, from the record files on disk (the directory is the id)."""
    data = Path(repo) / "data"
    parts = ([p.parent.name for p in data.glob("boards/*/*/board.md")] + [p.parent.name for p in data.glob("modules/*/module.md")]
             + [p.parent.name for p in data.glob("socs/*/chip.md")])
    return sorted([f"/parts/{i}" for i in parts] + [f"/firmware/{p.parent.name}" for p in data.glob("firmware/*/firmware.md")])


def _record_file(repo: Path, page: str) -> Path | None:
    kind, _, rid = page.strip("/").partition("/")
    data = Path(repo) / "data"
    found = ([data / "firmware" / rid / "firmware.md"] if kind == "firmware" else
             list(data.glob(f"boards/*/{rid}/board.md")) + [data / "modules" / rid / "module.md", data / "socs" / rid / "chip.md"]
             if kind == "parts" else [])
    return next((f for f in found if f.is_file()), None)


def _cited_names(fm: dict) -> list[str]:
    """The record's `name`, then each `aka` entry when a source cites the `aka` field. Nothing else may name a page."""
    names = [fm["name"]] if isinstance(fm.get("name"), str) and fm["name"].strip() else []
    if any(isinstance(s, dict) and s.get("field") == "aka" for s in fm.get("sources") or []):
        names += [a for a in fm.get("aka") or [] if isinstance(a, str) and a.strip()]
    return names


def align_changes(candidates: list[dict], repo: Path = REPO) -> list[dict]:
    """The ALIGN rule (docs/DARK-FACTORY.md ④, 2026-12-05): a detected candidate becomes a change only when one of the
    record's cited names carries every word the phrase misses (case, hyphen and space insensitive); the new slug is that
    name, slugified. No covering name = no change, with the reason. Slug only: a title is SEO text, the owner's."""
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    out = []
    for c in candidates:
        row = {**c, "change": None, "why": ""}
        f = _record_file(repo, c["page"])
        if f is None:
            row["why"] = "no record for the page"
            out.append(row)
            continue
        try:
            fm, _ = parse_frontmatter_text(f.read_text(encoding="utf-8"))
        except ValueError:
            row["why"] = "record unreadable"
            out.append(row)
            continue
        for name in _cited_names(fm or {}):
            words = re.findall(r"[a-z0-9]+", name.lower())
            if all(w in words or w in "".join(words) for w in c["missing"]):
                slug = "-".join(words)
                to = c["page"].rsplit("/", 1)[0] + "/" + slug
                if to != c["page"]:
                    row["change"] = {"from": c["page"], "to": to, "name": name}
                break
        if row["change"] is None:
            row["why"] = "no cited name carries " + ", ".join(f"'{w}'" for w in c["missing"])
        out.append(row)
    return out


def align_line(rows: list[dict]) -> str:
    n, m = len(rows), sum(1 for r in rows if r.get("change"))
    head = f"align: {n} candidate{'' if n == 1 else 's'}, {m} change{'' if m == 1 else 's'}"
    detail = "; ".join(f"{r['change']['from']} → {r['change']['to']}" if r.get("change")
                       else f"{r['page']} ← \"{r['query']}\": {r['why']}" for r in rows)
    return f"{head} ({detail})" if rows else head


def snapshot(ex, today: date, site: str, prop: str, fetch=None, th: dict | None = None,
             research_queue: Path | None = None, catalog: list[str] | None = None) -> dict:
    """The day's measures. Search Console is read up to today - 3 (final data)."""
    th = th or jd.load_thresholds()
    end = today - timedelta(days=3)
    start63, start28, start35 = end - timedelta(days=62), end - timedelta(days=27), end - timedelta(days=34)
    site_daily = {r["keys"][0]: {"clicks": int(r.get("clicks") or 0), "impressions": int(r.get("impressions") or 0)}
                  for r in _gsc(ex, site, start63, end, ["date"], 1000)}
    for r in _ga4(ex, prop, start63, end, ["date"], ["engagedSessions", "activeUsers"]):
        d = _ga_date(r["dimensionValues"][0]["value"])
        site_daily.setdefault(d, {}).update(engaged=int(r["metricValues"][0]["value"]), users=int(r["metricValues"][1]["value"]))
    flash_rows = _ga4(ex, prop, start63, end, ["date"], ["eventCount"], event=FLASH_EVENT)
    if flash_rows:                      # GA4 sends no row for a day with no event: a quiet day is 0, not missing
        for k in range(63):
            site_daily.setdefault((start63 + timedelta(days=k)).isoformat(), {}).setdefault("flashes", 0)
    for r in flash_rows:
        site_daily.setdefault(_ga_date(r["dimensionValues"][0]["value"]), {})["flashes"] = int(r["metricValues"][0]["value"])
    metric = lambda r: {"clicks": int(r.get("clicks") or 0), "impressions": int(r.get("impressions") or 0),
                        "ctr": round(float(r.get("ctr") or 0), 4), "position": round(float(r.get("position") or 0), 1)}
    all_pages = _gsc(ex, site, start28, end, ["page"], 25000)
    pages = sorted(({"page": _path(r["keys"][0]), **metric(r)} for r in all_pages), key=lambda x: -x["clicks"])[:300]
    queries = sorted(({"query": r["keys"][0], **metric(r)} for r in _gsc(ex, site, start28, end, ["query"], 300)),
                     key=lambda x: -x["clicks"])
    page_daily: dict[str, dict] = {}
    for r in _gsc(ex, site, start35, end, ["page", "date"], 25000):
        if int(r.get("clicks") or 0):
            page_daily.setdefault(_path(r["keys"][0]), {})[r["keys"][1]] = int(r["clicks"])
    top_query: dict[str, list] = {}
    for r in _gsc(ex, site, start28, end, ["page", "query"], 25000):
        p, imp = _path(r["keys"][0]), int(r.get("impressions") or 0)
        if imp >= th["align_min_impressions"] and imp > (top_query.get(p) or [None, -1])[1]:
            top_query[p] = [r["keys"][1], imp]
    landing = [{"page": _path(r["dimensionValues"][0]["value"]), "engaged": int(r["metricValues"][0]["value"]),
                "users": int(r["metricValues"][1]["value"])}
               for r in _ga4(ex, prop, start28, end, ["landingPage"], ["engagedSessions", "activeUsers"])]
    checked = ["/"] + [p["page"] for p in pages[:STATUS_TOP_PAGES]] + sorted(top_query)
    checks = status_checks(list(dict.fromkeys(checked)), fetch)
    catalog = catalog_pages() if catalog is None else list(catalog)
    return {"date": today.isoformat(), "gsc_end": end.isoformat(), "site_daily": dict(sorted(site_daily.items())),
            "pages_28d": pages, "queries_28d": queries, "page_daily": page_daily, "page_top_query": top_query,
            "ga4_landing_28d": sorted(landing, key=lambda x: -x["engaged"])[:300],
            "indexed_proxy": sum(1 for r in all_pages if int(r.get("impressions") or 0) >= 1), "status": checks,
            "site_search": site_search(ex, prop, start28, end, research_queue),
            "catalog_pages": len(catalog), "zero_impression_28d": sorted(
                set(catalog) - {_path(r["keys"][0]) for r in all_pages if int(r.get("impressions") or 0) >= 1})}


def series(snap: dict, metric: str) -> list:
    return [(date.fromisoformat(d), v.get(metric)) for d, v in snap["site_daily"].items()]


def changes(log_text: str) -> list[dict]:
    """`git log --first-parent --format='@@ %h %cI %s' --name-only -- data/ apps/web` -> changes with their pages."""
    import outcomes
    out, cur = [], None
    for line in (log_text or "").splitlines():
        if line.startswith("@@ "):
            sha, at, *subject = line[3:].split(" ", 2)
            cur = {"sha": sha, "day": at[:10], "subject": (subject or [""])[0], "paths": [], "pages": []}
            out.append(cur)
        elif line.strip() and cur is not None:
            cur["paths"].append(line.strip())
            for u in outcomes._urls(line.strip()):
                if u not in cur["pages"]:
                    cur["pages"].append(u)
    return out


def git_changes(days: int = 14, repo: Path = REPO) -> list[dict]:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    text = subprocess.run(["git", "log", "--first-parent", "origin/main", f"--since={since}", "--format=@@ %h %cI %s",
                           "--name-only", "--", "data/", "apps/web/"], cwd=repo, capture_output=True, text=True).stdout
    return changes(text)


def other_records(repo: Path = REPO) -> set[str]:
    words = set()
    for d in list((repo / "data" / "firmware").glob("*")) + list((repo / "data" / "boards").glob("*/*")):
        words |= set(re.findall(r"[a-z0-9]+", d.name.lower()))
    return {w for w in words if len(w) > 2} - jd.GENERIC


def evaluate(snap: dict, week_ago: dict | None, recent: list[dict], th: dict, others: set[str]) -> dict:
    day = date.fromisoformat(snap["gsc_end"])
    site = jd.detect({m: series(snap, m) for m in ("clicks", "impressions", "engaged", "flashes")}, day, th)
    pages = {p: {date.fromisoformat(d): c for d, c in v.items()} for p, v in snap["page_daily"].items()}
    page_alarms = jd.page_alarms(pages, day, th)
    indexed = jd.indexed_alarm(snap.get("indexed_proxy"), (week_ago or {}).get("indexed_proxy"), th)
    uptime = jd.uptime_alarm(snap.get("status"), th)
    titles = {c["url"]: c.get("title") or "" for c in snap.get("status") or []}
    align = jd.align_mismatches({p: tuple(v) for p, v in snap.get("page_top_query", {}).items()}, titles, th, others)
    moved = list(dict.fromkeys([a["page"] for a in page_alarms] + movers(snap, day)))
    level = max((site["level"], "ALARM" if page_alarms else "OK", indexed["level"], uptime["level"]),
                key=lambda l: {"ALARM": 3, "WATCH": 2}.get(l, 0))
    suspects = jd.diagnose(moved, recent) if level in ("ALARM", "WATCH") or site["spikes"] else []
    return {"level": level if level in ("ALARM", "WATCH") else "OK", "site": site, "page_alarms": page_alarms,
            "indexed": indexed, "uptime": uptime, "align": align, "align_changes": align_changes(align),
            "suspects": suspects}


def movers(snap: dict, day: date, n: int = 5) -> list[str]:
    """The pages whose clicks moved most (either way), last 7 days against the 7 before."""
    def week(v, start):
        return sum(v.get((day - timedelta(days=k)).isoformat(), 0) for k in range(start, start + 7))
    delta = {p: week(v, 0) - week(v, 7) for p, v in snap.get("page_daily", {}).items()}
    return [p for p, d in sorted(delta.items(), key=lambda kv: (-abs(kv[1]), kv[0]))[:n] if d]


def pending_snapshots(repo_dir: Path, state: Path) -> list[tuple[Path, Path]]:
    """State-dir snapshots not yet in docs/telemetry/judge/ (the tick copies them into its commit)."""
    out = []
    for src in sorted(Path(state).glob("judge-*.json")):
        dest = Path(repo_dir) / f"{src.stem.removeprefix('judge-')}.json"
        if not dest.exists():
            out.append((src, dest))
    return out


def act(result: dict, today: date, state: Path, dry_run: bool) -> list[str]:
    if result["level"] != "ALARM":
        return []
    actions = [f"ALIGN frozen for {today.isoformat()} (align_automerge off for the day)",
               "ALIGN changes in the window to revert: none (the ALIGN stage is not built yet)"]
    if any(s.get("site_wide") for s in result["suspects"]) and result["uptime"]["fails"]:
        actions.append("a web deploy in the window and failing status checks: the owner may roll back on Vercel "
                       "(`vercel rollback` with the owner's token)")
    if not dry_run:
        state.mkdir(parents=True, exist_ok=True)
        (state / f"align-freeze-{today.isoformat()}.json").write_text(json.dumps({"date": today.isoformat(),
                                                                                  "reason": result["level"]}))
    return actions


def _open_prs() -> list | None:
    """Every open PR with its labels and creation time, read the way the tick reads them (gh, in the repo)."""
    try:
        p = subprocess.run(["gh", "pr", "list", "--state", "open", "--limit", "200", "--json", "number,createdAt,labels"],
                           cwd=REPO, capture_output=True, text=True, timeout=60)
        prs = json.loads(p.stdout or "null") if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return prs if isinstance(prs, list) else None


def review_queue_line(listing=_open_prs) -> str:
    """The tick's review-queue line (review_routing.queue_line) for the daily report: the same count, the same cap."""
    try:
        import review_routing
    except ImportError as e:
        return f"review queue: unreadable ({e})"
    prs = listing()
    if prs is None:
        return "review queue: unreadable (GitHub PR list failed)"
    review = [pr for pr in prs if isinstance(pr, dict) and review_routing.has_review_label(pr)]
    return review_routing.queue_line(review, review_routing.MAX_OPEN_REVIEW_PRS)


def daily_text(snap: dict, result: dict, actions: list[str], shipped: list[dict], queue: str | None = None) -> str:
    sd = snap["site_daily"]
    days = sorted(sd)[-2:]
    y = sd.get(days[-1], {}) if days else {}
    b = sd.get(days[0], {}) if len(days) == 2 else {}
    head = (f"GUARD daily {snap['date']} (Search Console to {snap['gsc_end']}): " + ", ".join(
        f"{m} {y.get(m)} (day before {b.get(m)})" for m in ("clicks", "impressions", "engaged", "flashes")))
    lines = [head, jd.verdict_line(result["site"])]
    for s in result["site"]["spikes"]:
        lines.append(f"spike {s['direction']}: {s['metric']} {s['value']} on {s['day']} ({s['ratio']}x the 28-day median {s['median']})")
    for a in result["page_alarms"]:
        lines.append(f"page alarm: {a['page']} {a['mean_7d']}/day vs {a['mean_28d']}/day before")
    lines.append(f"indexed proxy (pages with impressions in 28 d): {result['indexed']['level']} {result['indexed'].get('today')}"
                 f" vs {result['indexed'].get('week_ago')} a week ago")
    lines.append(f"status checks: {result['uptime']['checked']} checked, {len(result['uptime']['fails'])} failed"
                 + "".join(f"; {f['url']} {f['status']}" for f in result['uptime']['fails']))
    align = result["align"]
    lines.append("ALIGN detection: " + ("no page whose top query differs from its slug or title" if not align else
                 "; ".join(f"{a['page']} ← \"{a['query']}\" ({a['impressions']} impr, missing {', '.join(a['missing'])}, {a['kind']})"
                           for a in align)))
    lines.append(align_line(result.get("align_changes") or []))
    if result["suspects"]:
        lines.append("suspects (our changes, prior 14 days): " + "; ".join(
            f"{s['sha']} {s['day']} {s['subject']}" + (f" [{', '.join(s['pages'])}]" if s['pages'] else " [site-wide]")
            for s in result["suspects"]))
    elif result["level"] != "OK":
        lines.append("suspects: no change on our side in the window (external: index, algorithm, season)")
    lines += [f"act: {a}" for a in actions]
    lines.append("shipped yesterday: " + (", ".join(f"{c['sha']} {c['subject']}" for c in shipped) or "nothing"))
    zero = snap.get("zero_impression_28d")
    if isinstance(zero, list):
        lines.append(f"S5: {len(zero)} pages earned nothing in 28 d (of {snap.get('catalog_pages', '?')} catalog pages)")
    ss = snap.get("site_search")
    if isinstance(ss, dict):
        lines.append(f"site search: ask box unused (0 submits/28 d), queue {ss['zero_result_queue']}"
                     if not ss["events_28d"] else
                     f"site search: {ss['events_28d']} submits/28 d ({ss['with_term_28d']} with a term), "
                     f"queue {ss['zero_result_queue']}")
    if queue:
        lines.append(queue)
    return "\n".join(lines)


def weekly_text(snap: dict, recent: list[dict], th: dict) -> str:
    sd = snap["site_daily"]
    days = sorted(sd)
    weeks = []
    for k in range(8, 0, -1):
        chunk = days[-7 * k:len(days) - 7 * (k - 1)] if k > 1 else days[-7:]
        if len(chunk) == 7:
            weeks.append((chunk[0], sum(sd[d].get("clicks") or 0 for d in chunk), sum(sd[d].get("engaged") or 0 for d in chunk)))
    curve = " | ".join(f"{w[0]}: clicks {w[1]}, engaged {w[2]}" for w in weeks)
    last, prev = (weeks[-1], weeks[-2]) if len(weeks) >= 2 else (None, None)
    verdict = "n/a"
    if last and prev and prev[1] and prev[2]:
        c, e = last[1] / prev[1] - 1, last[2] / prev[2] - 1
        verdict = "up" if c > th["up"] and e > th["up"] else "down" if c < th["watch"] and e < th["watch"] else "flat"
        verdict += f" (clicks {c * 100:+.0f}%, engaged {e * 100:+.0f}%)"
    pd = snap["page_daily"]
    end = date.fromisoformat(snap["gsc_end"])
    delta = {p: sum(v.get((end - timedelta(days=k)).isoformat(), 0) for k in range(7))
             - sum(v.get((end - timedelta(days=k)).isoformat(), 0) for k in range(7, 14)) for p, v in pd.items()}
    ranked = sorted(delta.items(), key=lambda kv: kv[1])
    return "\n".join([f"GUARD weekly {snap['date']}: the week is {verdict}", "8 weeks: " + curve,
                      "winners: " + ", ".join(f"{p} {d:+d}" for p, d in ranked[::-1][:5] if d > 0),
                      "losers: " + ", ".join(f"{p} {d:+d}" for p, d in ranked[:5] if d < 0),
                      f"our changes this week: {len([c for c in recent if c['day'] >= (end - timedelta(days=7)).isoformat()])}"])


def post(text: str) -> None:
    import notify
    import runner_gates
    notify.send_telegram(text)
    room = os.environ.get("JR_JUDGE_ROOM")
    if room:
        runner_gates.post_room(text, env={**os.environ, "JR_ROOM": room})


def _load(path: Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def load_snapshot(state: Path, today: date) -> dict | None:
    """The snapshot of `today`: the runner's state dir first, then the copy the tick committed."""
    return _load(state / f"judge-{today.isoformat()}.json") or _load(REPO / RELDIR / f"{today.isoformat()}.json")


def report_360_text(snap: dict | None, state: Path) -> str:
    """The weekly 360 (jr/report_360.py), or one line saying why it could not be built: never silence."""
    try:
        import report_360
        return report_360.report(REPO, state, datetime.now(timezone.utc).date(), snap,
                                 operator_state=operator_state_dir() or state)
    except Exception as e:  # noqa: BLE001 - the judge's own post must never be lost to the 360
        return f"360 failed: {type(e).__name__}: {e}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["snapshot", "daily", "weekly"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    today, state, th = datetime.now(timezone.utc).date(), state_dir(), jd.load_thresholds()
    if args.cmd == "snapshot":
        import telemetry
        snap = snapshot(telemetry._ex, today, telemetry.GSC_SITE, telemetry.GA4_PROPERTY, th=th)
        state.mkdir(parents=True, exist_ok=True)
        (state / f"judge-{today.isoformat()}.json").write_text(json.dumps(snap, sort_keys=True))
        print(f"judge snapshot {today}: {len(snap['pages_28d'])} pages, indexed proxy {snap['indexed_proxy']}")
        return 0
    snap = load_snapshot(state, today)
    if snap is None:
        print(f"GUARD {args.cmd}: no snapshot for {today} yet (run `snapshot` first)")
        if args.cmd == "weekly":                       # the 360 reads far more than the curves: it still goes out
            _say(report_360_text(None, state), args.dry_run)
        return 1
    recent = git_changes(14)
    if args.cmd == "weekly":
        text = weekly_text(snap, recent, th)
    else:
        # the state dir first, like today's snapshot: the judge runs as its own user, so the tick's git copy of its
        # snapshots stays empty (2026-12-05..14: every daily said "INSUFFICIENT 233 vs None a week ago")
        week_ago = load_snapshot(state, today - timedelta(days=7))
        result = evaluate(snap, week_ago, recent, th, other_records())
        actions = act(result, today, state, args.dry_run)
        shipped = [c for c in recent if c["day"] == (today - timedelta(days=1)).isoformat()]
        text = daily_text(snap, result, actions, shipped, queue=review_queue_line())
    _say(text, args.dry_run)
    if args.cmd == "weekly":                           # the 360 (docs/DARK-FACTORY.md ⑦), after the curves
        _say(report_360_text(snap, state), args.dry_run)
    return 0


def _say(text: str, dry_run: bool) -> None:
    print(text)
    if not dry_run:
        post(text)


if __name__ == "__main__":
    sys.exit(main())
