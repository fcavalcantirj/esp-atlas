"""EspAtlas Jr — the daily dead-source report (jr/source_run.py), the dead_source class's source
(SPEC-demand-work-consumer.md "Dead-source work").

Mirrors jr/quote_run.py for the demand runner: once a day, in the run's fresh worktree, every `sources[].url` of every
catalog record is checked once through scripts/check_sources_live.check_url — the script's own status rule, retries
and User-Agent, never a copy — and the result lands as `docs/demand/source-report.json`. Deterministic, no LLM.

Anti-waste, so the coding delegate is never spent on a page that was down for a day:
- `dead` is this run's DEAD urls (with the detail and the citing records): the next run's memory;
- `records` lists, per record, only the {field, url, detail} entries whose url was DEAD in this run AND in the
  previous committed report's `dead` (two consecutive daily runs). The broker (jr/demand_broker.intake) turns each
  such record into ONE dead-source work item;
- INCONCLUSIVE (429/5xx after retries, a timeout, a network error, an unexpected status) is never listed;
- `complete` is False when the budget ran out before every url answered, or when more than MAX_INCONCLUSIVE_SHARE of
  the urls were INCONCLUSIVE (the network, not the sites): an incomplete report starts no new work.

Fail closed: a report whose lists did not change is `unchanged` and lands nothing (counts alone never land it); any
error outside one url's check is `deferred` and the previous report stays. The report carries no page content, only
what the records already hold (paths, ids, fields, urls) and each dead url's status.
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "apps" / "core" / "src"))

STATE_PATH = "docs/demand/source-report.json"
VERSION = 1
BUDGET_SECONDS = 240.0
WORKERS = 8
MAX_INCONCLUSIVE_SHARE = 0.25     # above it, the run says more about the network than about the sites
DETAIL_LIMIT = 200


@dataclass
class RefreshResult:
    status: str                      # updated | unchanged | deferred
    changed_paths: tuple = ()
    error: str = ""
    counts: dict = field(default_factory=dict)
    complete: bool = False

    def report(self) -> dict:
        return {"status": self.status, "changed_paths": list(self.changed_paths), "error": self.error,
                "counts": dict(self.counts), "complete": self.complete}


def _previous_dead(doc) -> set:
    """The urls the previous committed report found DEAD; nothing from an unreadable report."""
    if not isinstance(doc, dict) or doc.get("version") != VERSION or not isinstance(doc.get("dead"), list):
        return set()
    return {row["url"] for row in doc["dead"] if isinstance(row, dict) and isinstance(row.get("url"), str)}


def _comparable(doc) -> tuple:
    """What makes two reports the same: their two lists and `complete`, never the counts or the date."""
    if not isinstance(doc, dict):
        return ()
    return (json.dumps(doc.get("records"), sort_keys=True), json.dumps(doc.get("dead"), sort_keys=True),
            doc.get("complete"))


def _cited(wt: Path, paths) -> list[tuple[str, str, list]]:
    """[(record path relative to the worktree, record id, [(field, url), ...])] for every catalog record."""
    from esp_atlas_core.frontmatter import iter_data_files, parse_frontmatter
    files = list(paths) if paths is not None else [p for _k, p in iter_data_files(wt / "data")]
    root, out = wt.resolve(), []
    for path in files:
        fm, _body = parse_frontmatter(Path(path))
        rel = str(Path(path).resolve().relative_to(root))
        rows = [(str(s.get("field") or ""), s["url"]) for s in (fm.get("sources") or [])
                if isinstance(s, dict) and isinstance(s.get("url"), str) and s["url"].strip()]
        if rows:
            out.append((rel, str(fm.get("id") or ""), rows))
    return out


def _check_all(urls: list, check, *, budget_seconds: float | None, clock, workers: int) -> tuple[dict, bool]:
    """{url: (status, detail)} for the urls answered inside the budget, and whether every url was answered."""
    start = clock()
    results, complete = {}, True
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {}
        for url in urls:
            if budget_seconds is not None and clock() - start > budget_seconds:
                complete = False
                break
            futures[url] = pool.submit(check, url)
        remaining = None if budget_seconds is None else max(0.0, budget_seconds - (clock() - start))
        done, _late = wait(list(futures.values()), timeout=remaining)
        for url, fut in futures.items():
            if fut not in done:
                fut.cancel()
                complete = False
                continue
            try:
                results[url] = fut.result()
            except Exception as e:  # noqa: BLE001 — an error check_url does not classify proves nothing: INCONCLUSIVE
                results[url] = ("INCONCLUSIVE", f"not checked ({type(e).__name__})")
    return results, complete


def build(cited: list, results: dict, *, previous_dead: set, today: str, complete: bool) -> dict:
    """The report from one run's answers (pure). `complete` is the budget's verdict; the inconclusive share may
    still turn it False."""
    urls = list(dict.fromkeys(u for _r, _i, rows in cited for _f, u in rows))
    status = {u: results[u] for u in urls if u in results}
    dead_now = {u for u, (s, _d) in status.items() if s == "DEAD"}
    inconclusive = sum(1 for s, _d in status.values() if s == "INCONCLUSIVE")
    if urls and inconclusive / len(urls) > MAX_INCONCLUSIVE_SHARE:
        complete = False
    detail = {u: str(status[u][1])[:DETAIL_LIMIT] for u in dead_now}
    dead = [{"url": u, "detail": detail[u], "records": sorted({r for r, _i, rows in cited for _f, x in rows if x == u})}
            for u in sorted(dead_now)]
    confirmed = dead_now & previous_dead          # DEAD in this run AND in the previous report: two runs in a row
    records = []
    for rel, rid, rows in sorted(cited):
        entries = [{"field": f, "url": u, "detail": detail[u]} for f, u in rows if u in confirmed]
        if entries:
            records.append({"record": rel, "id": rid, "dead": entries})
    return {"version": VERSION, "date": today, "complete": complete, "records": records, "dead": dead,
            "counts": {"urls": len(urls), "checked": len(status), "alive": sum(1 for s, _d in status.values() if s == "ALIVE"),
                       "dead": len(dead_now), "inconclusive": inconclusive, "listed": len(confirmed),
                       "records": len(records)}}


def refresh_worktree(wt_path: Path, *, now: datetime, client=None, sleep=None, budget_seconds: float = BUDGET_SECONDS,
                     workers: int = WORKERS, clock=time.monotonic, paths=None) -> RefreshResult:
    """Write the day's report into the worktree (or leave it) and say what changed. `client` is an httpx.Client
    with check_sources_live's timeout and User-Agent by default; `paths` the records to read (default: every
    data/**/*.md of the worktree)."""
    import check_sources_live
    wt = Path(wt_path)
    today = now.astimezone(timezone.utc).date().isoformat()
    target = wt / STATE_PATH
    try:
        previous = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else None
    except (OSError, ValueError):
        previous = None
    own_client = None
    try:
        cited = _cited(wt, paths)
        if client is None:
            if check_sources_live.httpx is None:
                return RefreshResult("deferred", error="httpx not installed: no url can be checked")
            own_client = client = check_sources_live.httpx.Client(
                timeout=check_sources_live.TIMEOUT_SECONDS, headers={"User-Agent": check_sources_live.USER_AGENT})
        pause = sleep or time.sleep
        urls = list(dict.fromkeys(u for _r, _i, rows in cited for _f, u in rows))
        results, answered = _check_all(urls, lambda u: check_sources_live.check_url(client, u, sleep=pause),
                                       budget_seconds=budget_seconds, clock=clock, workers=workers)
        doc = build(cited, results, previous_dead=_previous_dead(previous), today=today, complete=answered)
    except Exception as e:  # noqa: BLE001 — a failed run is a deferral; the previous report stays
        return RefreshResult("deferred", error=f"{type(e).__name__}: {str(e)[:200]}")
    finally:
        if own_client is not None:
            own_client.close()
    counts = dict(doc["counts"])
    if _comparable(previous) == _comparable(doc):
        return RefreshResult("unchanged", counts=counts, complete=doc["complete"])
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(target)
    return RefreshResult("updated", changed_paths=(STATE_PATH,), counts=counts, complete=doc["complete"])
