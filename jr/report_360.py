"""EspAtlas Jr — the weekly 360 (jr/report_360.py; docs/DARK-FACTORY.md ⑦: "the queries of the 2026-12-04 study as a
script", posted by the judge-weekly job after the judge's curves).

    python3 jr/report_360.py [--today YYYY-MM-DD]       # print it (judge_store.py weekly posts it)

One line per measure of the study, each re-read from its own source: the committed files (docs/demand, docs/telemetry,
data/), first-parent git history, the judge's snapshot, the runner's state dir, the GitHub API (4 calls) and the host.
A source that cannot be read makes its line say "<label>: unavailable (<why>)", never a zero, and never stops the rest.
No Search Console or GA4 call of its own: the curves come from the judge's snapshot (jr/judge_store.py).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

REPO = Path(__file__).resolve().parent.parent
_CORE_SRC = REPO / "apps" / "core" / "src"
if str(_CORE_SRC) not in sys.path:
    sys.path.insert(0, str(_CORE_SRC))

MAX_CHARS = 3800                     # one Telegram message (4096) with room to spare
DEFAULT_SLUG = "fcavalcantirj/esp-atlas"
GH_CALL_BUDGET = 150                 # jr/budget.DEFAULT_MAX_CALLS, the tick's per-run gh budget
GAPS = (("COVERED_OK", "covered"), ("RANKS_POORLY", "rank poorly"), ("UNCOVERED", "uncovered"),
        ("UNRESOLVED", "unresolved"))
LANES = ("tick", "backfill", "demand", "seo_title", "person")
_TYPES = (("board", re.compile(r"^data/boards/[^/]+/[^/]+/board\.md$")),
          ("firmware", re.compile(r"^data/firmware/[^/]+/firmware\.md$")),
          ("recipe", re.compile(r"^data/recipes/[^/]+/recipe\.md$")))


def _unavailable(label: str, why) -> str:
    return f"{label}: unavailable ({why})"


def _load(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _rows(path: Path) -> list[dict]:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"{p.name} not found")
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


# ─── JUDGE ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def judge_line(snap: dict | None) -> str:
    """28 days against the 28 before, from the judge's snapshot (Search Console + GA4, China/Singapore excluded)."""
    label = "JUDGE 28 d (the 28 before)"
    if not snap:
        return _unavailable(label, "no judge snapshot for today")
    sd = snap.get("site_daily") or {}
    parts = []
    for key, name in (("clicks", "GSC clicks"), ("impressions", "impressions"), ("engaged", "GA4 engaged sessions"),
                      ("users", "users"), ("flashes", "flash_open")):
        days = sorted(d for d, v in sd.items() if isinstance(v, dict) and key in v)
        if len(days) < 56:
            return _unavailable(label, f"{len(days)} days of {key} in the snapshot, 56 needed")
        cur = sum(int(sd[d][key]) for d in days[-28:])
        prev = sum(int(sd[d][key]) for d in days[-56:-28])
        parts.append(f"{name} {cur:,} ({prev:,})")
    return f"{label}: " + " · ".join(parts)


# ─── SENSE ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def _latest_demand(repo: Path, today: date) -> Path:
    snaps = sorted(p for p in (Path(repo) / "docs" / "demand").glob("20??-??-??.json") if p.stem <= today.isoformat())
    if not snaps:
        raise FileNotFoundError("no docs/demand/<date>.json")
    return snaps[-1]


def demand_line(repo: Path, today: date) -> str:
    """What people search (Search Console, jr/demand.py): the latest daily snapshot's terms by gap class."""
    path = _latest_demand(repo, today)
    d = _load(path)
    items = d.get("items") or []
    n = len(items)
    by = {}
    for i in items:
        by[i.get("gap")] = by.get(i.get("gap"), 0) + 1
    gaps = ", ".join(f"{by.get(k, 0)} {name}" for k, name in GAPS)
    poor = sorted((i for i in items if i.get("gap") == "RANKS_POORLY"), key=lambda i: -(i.get("impressions") or 0))
    poor_txt = "; ".join(f"{i.get('term')} {i.get('impressions') or 0} imp pos {round(i.get('position') or 0)}"
                         for i in poor[:5])
    if d.get("trends_ok") is False:
        trends = f"Trends error: {d.get('trends_error') or 'unknown'}"
    elif d.get("trends_ok") is True:
        trends = "Trends ok"
    else:
        trends = "Trends not recorded"
    nonzero = sum(1 for i in items if i.get("trends_interest"))
    return (f"demand {n} terms ({path.stem}): {gaps}" + (f" · ranks poorly: {poor_txt}" if poor_txt else "")
            + f" · {trends}, nonzero on {nonzero}/{n}")


def queues_line(repo: Path) -> str:
    """The GA4 zero-result research queue and the pamfinds leads (identity leads only)."""
    demand = Path(repo) / "docs" / "demand"
    cands = (_load(demand / "research-queue.json").get("candidates") or {}).values()
    open_n = sum(1 for c in cands if c.get("status") != "closed")
    leads = _load(demand / "pam-leads.json").get("leads") or []
    gaps = [ld.get("name_hint") or ld.get("source_id") for ld in leads if ld.get("status") == "potential_identity_gap"]
    return (f"research queue {open_n} open of {len(cands)} · PAM {len(gaps)} gaps of {len(leads)} leads"
            + (f" ({', '.join(str(g) for g in gaps)})" if gaps else ""))


def _ticks_since(rows: list[dict], start: datetime) -> list[dict]:
    out = []
    for r in rows:
        try:
            at = datetime.fromisoformat(str(r.get("tick")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if at >= start:
            out.append(r)
    return out


def supply_line(repo: Path, today: date) -> str:
    """What exists to catalogue: the launcher backlog the last tick saw, admits in 7 days, topics in the last 24 ticks
    (docs/telemetry/yield.jsonl, one row per content stage per tick)."""
    rows = _rows(Path(repo) / "docs" / "telemetry" / "yield.jsonl")
    admit = [r for r in rows if r.get("stage") == "admit"]
    with_backlog = [r for r in admit if isinstance((r.get("counts") or {}).get("backlog"), int)]
    backlog = (f"launcher backlog {with_backlog[-1]['counts']['backlog']} undecided ({with_backlog[-1].get('tick')})"
               if with_backlog else "launcher backlog not recorded")
    start = datetime(today.year, today.month, today.day, tzinfo=timezone.utc) - timedelta(days=7)
    week = _ticks_since(admit, start)
    topics = [r for r in rows if r.get("stage") == "admit_topics"][-24:]
    return (f"{backlog} · admit {sum(int(r.get('produced') or 0) for r in week)} of "
            f"{sum(int(r.get('units') or 0) for r in week)} units in 7 d · topics "
            f"{sum(int(r.get('produced') or 0) for r in topics)} of {sum(int(r.get('units') or 0) for r in topics)} "
            f"units (last {len(topics)} ticks)")


# ─── ACT ─────────────────────────────────────────────────────────────────────────────────────────────────────────────

def records_line(repo: Path, today: date, ref: str = "origin/main") -> str:
    """Records added in 7 and 30 days by lane and type: first-parent history of data/, each merge's lane from its
    subject (jr/outcomes.lane_of, the outcome loop's own rule), each added record file counted once."""
    from outcomes import lane_of
    since = today - timedelta(days=30)
    text = subprocess.run(["git", "log", "--first-parent", ref, f"--since={since.isoformat()}T00:00:00Z",
                           "--format=@@ %cI %s", "--name-status", "--", "data/"],
                          cwd=repo, capture_output=True, text=True, check=True).stdout
    counts: dict = {}
    tick_days: set = set()
    lane, day = None, None
    for line in text.splitlines():
        if line.startswith("@@ "):
            at, _, subject = line[3:].partition(" ")
            lane = lane_of(subject)
            day = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(timezone.utc).date()
            continue
        if "\t" not in line or lane is None:
            continue
        status, path = line.split("\t")[0], line.split("\t")[-1]
        if not status.startswith("A"):
            continue
        kind = next((k for k, rx in _TYPES if rx.match(path)), None)
        if kind is None:
            continue
        c = counts.setdefault((lane, kind), [0, 0])
        c[1] += 1
        if day > today - timedelta(days=7):
            c[0] += 1
        if lane == "tick":
            tick_days.add(day)
    parts = [f"{ln} {k} {counts[(ln, k)][0]}/{counts[(ln, k)][1]}" for ln in LANES for k, _ in _TYPES
             if (ln, k) in counts]
    empty = sum(1 for k in range(7) if today - timedelta(days=k) not in tick_days)
    return (f"records added 7 d/30 d: {', '.join(parts) or 'none'} · {empty} of the last 7 days with no tick record")


def _search_count(gh, q: str) -> int:
    return int(gh(f"search/issues?q={quote(q, safe='')}&per_page=1").get("total_count") or 0)


def prs_line(gh, today: date, slug: str) -> str:
    """Jr's PRs (branches jr/…) in 30 days: merged, closed unmerged, and the closes that were timeouts."""
    label = "Jr PRs 30 d"
    since = (today - timedelta(days=30)).isoformat()
    base = f"repo:{slug} is:pr head:jr"
    try:
        merged = _search_count(gh, f"{base} is:merged merged:>={since}")
        closed = _search_count(gh, f"{base} is:unmerged closed:>={since}")
        timeouts = _search_count(gh, f"{base} is:closed label:jr-timeout closed:>={since}")
    except Exception as e:  # noqa: BLE001 - any failure is reported on the line, never raised
        return _unavailable(label, f"{type(e).__name__}: {e}")
    return f"{label}: {merged} merged, {closed} closed unmerged ({timeouts} timeouts)"


# ─── DEEPEN ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def _photos(repo: Path) -> tuple[int, int]:
    from esp_atlas_core.frontmatter import parse_frontmatter
    boards = sorted((Path(repo) / "data" / "boards").glob("*/*/board.md"))
    with_photo = 0
    for p in boards:
        fm, _ = parse_frontmatter(p)
        im = (fm or {}).get("images")
        if isinstance(im, dict) and im.get("photo"):
            with_photo += 1
    return with_photo, len(boards)


def gauge_line(repo: Path, today: date) -> str:
    """The data-completion gauge (docs/telemetry/data-trend.jsonl) against a week before, and the photos."""
    rows = [r for r in _rows(Path(repo) / "docs" / "telemetry" / "data-trend.jsonl") if str(r.get("date")) <= today.isoformat()]
    if not rows:
        raise FileNotFoundError("no data-trend row")
    last = rows[-1]
    week = [r for r in rows if str(r.get("date")) <= (today - timedelta(days=7)).isoformat()]
    delta = f" (Δ7d {last['finite_overall_pct'] - week[-1]['finite_overall_pct']:+.1f})" if week else ""
    b = (last.get("entity_fields") or {}).get("boards") or {}
    fields = ", ".join(f"{name} {(b.get(key) or {}).get('count', '?')}" for key, name in (
        ("pinout", "pinout"), ("download_mode", "download_mode"), ("usb_serial", "usb_serial"),
        ("dimensions_mm", "dimensions"), ("images", "images")))
    photo, total = _photos(repo)
    return (f"gauge {last['finite_overall_pct']} %{delta} ({last.get('date')}): {fields} · photo {photo} of {total} "
            f"boards · zero-firmware boards {last.get('boards_zero_firmware')}")


def resolver_line(repo: Path, today: date) -> str:
    """The resolver lane: reservations (docs/demand/work-receipts.json) still without a PR, and the oldest."""
    receipts = _load(Path(repo) / "docs" / "demand" / "work-receipts.json").get("receipts") or []
    stuck = [r for r in receipts if str(r.get("branch", "")).startswith("jr/research-resolver-")
             and r.get("state") == "reserved" and not r.get("pr_url")]
    ages = [(today - date.fromisoformat(r["started_on"])).days for r in stuck if r.get("started_on")]
    return f"resolver reservations without a PR: {len(stuck)}" + (f" (oldest {max(ages)} d)" if ages else "")


# ─── VERIFY ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def _state_file(state: Path, name: str) -> dict:
    p = Path(state) / name
    if not p.is_file():
        raise FileNotFoundError(f"{name} not in {state}")
    return _load(p)


def lab_line(state: Path) -> str:
    """The hardware lab's verdicts (<state>/lab.json, jr/lab/service.py)."""
    try:
        lab = _state_file(state, "lab.json")
    except (OSError, ValueError) as e:
        return _unavailable("lab", e)
    return ("lab: " + ", ".join(f"{k} {len(lab.get(k) or {})}" for k in ("published", "parked", "inconclusive"))
            + (f", stranded {len(lab['stranded'])}" if lab.get("stranded") else ""))


def heal_line(state: Path, today: date) -> str:
    """Self-heal incidents and the scoreboard (<state>/heal-incidents.json, jr/ci_watch.py)."""
    try:
        store = _state_file(state, "heal-incidents.json")
    except (OSError, ValueError) as e:
        return _unavailable("self-heal", e)
    states = [str((i or {}).get("state")) for i in (store.get("incidents") or {}).values()]
    week = {(today - timedelta(days=k)).isoformat() for k in range(7)}
    ok = sum(1 for s in store.get("scoreboard") or [] if s.get("day") in week and s.get("ok"))
    return (f"self-heal: {len(states)} incidents, resolved {states.count('resolved')}, abandoned "
            f"{states.count('abandoned')}, needs-human open {states.count('needs_human')} · scoreboard ok {ok} of "
            "the last 7 days")


def ci_line(gh, slug: str) -> str:
    """CI wall time: the median of the last 20 completed pull-request runs of validate.yml."""
    label = "CI"
    try:
        runs = gh(f"repos/{slug}/actions/workflows/validate.yml/runs?event=pull_request&status=completed&per_page=20")
        mins = []
        for r in runs.get("workflow_runs") or []:
            a = datetime.fromisoformat(r["run_started_at"].replace("Z", "+00:00"))
            b = datetime.fromisoformat(r["updated_at"].replace("Z", "+00:00"))
            mins.append((b - a).total_seconds() / 60)
    except Exception as e:  # noqa: BLE001
        return _unavailable(label, f"{type(e).__name__}: {e}")
    if not mins:
        return _unavailable(label, "no completed PR runs")
    return f"CI median {round(statistics.median(mins))} min over the last {len(mins)} PR runs"


# ─── MEASURE · OBSERVE ───────────────────────────────────────────────────────────────────────────────────────────────

def yield_line(repo: Path) -> str:
    """Impressions per page at 14 days, per lane, for the latest week (docs/telemetry/lane-yield.jsonl)."""
    rows = _rows(Path(repo) / "docs" / "telemetry" / "lane-yield.jsonl")
    if not rows:
        raise FileNotFoundError("lane-yield.jsonl has no row")
    week = max(str(r.get("week")) for r in rows)
    latest = sorted((r for r in rows if str(r.get("week")) == week), key=lambda r: -(r.get("per_page") or 0))
    return f"14-d impressions per page ({week}): " + ", ".join(
        f"{r.get('lane')} {float(r.get('per_page') or 0):.1f} ({r.get('pages')} pages)" for r in latest)


def llm_line(state: Path, repo: Path, today: date) -> str:
    """LLM runs today against the committed caps (<state>/model-lanes.json, jr/providers.json)."""
    try:
        runs = _state_file(state, "model-lanes.json")
        caps = _load(Path(repo) / "jr" / "providers.json").get("max_runs_per_day") or {}
    except (OSError, ValueError) as e:
        return _unavailable("LLM runs today", e)
    used: dict = {}
    if runs.get("day") == today.isoformat():
        for key, n in (runs.get("runs") or {}).items():
            lane = key.split(":")[0]
            used[lane] = used.get(lane, 0) + int(n)
    return "LLM runs today: " + ", ".join(f"{lane} {used.get(lane, 0)}/{caps[lane]}" for lane in sorted(caps))


def default_host() -> dict:
    """This host's load, memory and root disk (Linux /proc; elsewhere what the OS gives)."""
    out = {"load": round(os.getloadavg()[0], 2), "disk_pct": round(100 * (1 - shutil.disk_usage("/").free
                                                                          / shutil.disk_usage("/").total))}
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k, _, v = line.partition(":")
        mem[k] = int(v.split()[0])
    out["ram_total_gb"] = round(mem["MemTotal"] / 1048576, 1)
    out["ram_used_gb"] = round((mem["MemTotal"] - mem["MemAvailable"]) / 1048576, 1)
    return out


def host_line(host=default_host) -> str:
    try:
        h = host()
        return f"host: load {h['load']}, RAM {h['ram_used_gb']}/{h['ram_total_gb']} GB, disk {h['disk_pct']} %"
    except Exception as e:  # noqa: BLE001
        return _unavailable("host", f"{type(e).__name__}: {e}")


def budget_line(repo: Path) -> str:
    """The last tick's GitHub calls against its budget (docs/telemetry/yield.jsonl)."""
    rows = [r for r in _rows(Path(repo) / "docs" / "telemetry" / "yield.jsonl") if r.get("calls") is not None]
    if not rows:
        raise FileNotFoundError("no tick row with calls")
    return f"gh calls last tick {rows[-1]['calls']}/{GH_CALL_BUDGET} ({rows[-1].get('tick')})"


# ─── the report ──────────────────────────────────────────────────────────────────────────────────────────────────────

def default_gh(path: str) -> dict:
    p = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip()[:160])
    return json.loads(p.stdout)


def _safe(label: str, fn, *args, **kwargs) -> str:
    try:
        return fn(*args, **kwargs)
    except Exception as e:  # noqa: BLE001 - one broken measure never stops the report
        return _unavailable(label, f"{type(e).__name__}: {e}")


def report(repo: Path, state: Path, today: date, snap: dict | None, gh=default_gh, host=default_host,
           slug: str | None = None, operator_state: Path | None = None) -> str:
    """`operator_state`: the dir the operator's jobs write lab.json, heal-incidents.json and model-lanes.json into (the
    tick, ci_watch, the lab service, model_lanes), when the judge runs with a state dir of its own; None reads them from
    `state`. judge_store.operator_state_dir() is the one place that reads it from the environment."""
    slug = slug or os.environ.get("GITHUB_REPOSITORY") or DEFAULT_SLUG
    ops = operator_state or state
    m = sys.modules[__name__]                          # look measures up at call time (tests replace one)
    sections = [
        ("JUDGE", [_safe("JUDGE", m.judge_line, snap)]),
        ("SENSE", [_safe("demand", m.demand_line, repo, today), _safe("queues", m.queues_line, repo),
                   _safe("supply", m.supply_line, repo, today)]),
        ("ACT", [_safe("records", m.records_line, repo, today), _safe("Jr PRs", m.prs_line, gh, today, slug)]),
        ("DEEPEN", [_safe("gauge", m.gauge_line, repo, today), _safe("resolver", m.resolver_line, repo, today)]),
        ("VERIFY", [_safe("lab", m.lab_line, ops), _safe("self-heal", m.heal_line, ops, today),
                    _safe("CI", m.ci_line, gh, slug)]),
        ("MEASURE", [_safe("yield", m.yield_line, repo)]),
        ("OBSERVE", [_safe("LLM", m.llm_line, ops, repo, today), _safe("host", m.host_line, host),
                     _safe("budget", m.budget_line, repo)]),
    ]
    text = f"360 · week to {today.isoformat()} · every number re-read from its source (docs/DARK-FACTORY.md ⑦)"
    for name, lines in sections:
        text += f"\n{name}\n" + "\n".join(f"- {line}" for line in lines)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS - 1] + "…"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=datetime.now(timezone.utc).date().isoformat())
    a = ap.parse_args(argv)
    import judge_store
    today = date.fromisoformat(a.today)
    state = judge_store.state_dir()
    snap = judge_store.load_snapshot(state, today)
    print(report(REPO, state, today, snap, operator_state=judge_store.operator_state_dir()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
