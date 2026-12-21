"""EspAtlas Jr — the hourly tick (jr/tick.py). Phase 2 skeleton: everything but the content.

    python3 jr/tick.py --dry-run          # every stage on a throwaway copy; lists what it WOULD write
    python3 jr/tick.py                    # the real thing (hermes cron `jr-tick`, via scripts/jr-tick.sh)

One tick, in order (PLAN §3.2):

 1. Preflight — a real run first takes an exclusive non-blocking flock (DEFAULT_TICK_LOCK, outside
    the repo; JR_TICK_LOCK overrides): held → "another tick is running", nothing else happens.
    Then: GitHub rate limit ≥ 500 remaining. Then the open Jr tick PRs — the Jr bot's
    own, never a fork's (pending_prs.eligible): one that is CONFLICTING or open longer than 3 h
    and changes ONLY bookkeeping (jr/proposed_ledger.json, docs/telemetry/**) was superseded by
    later ticks — it is closed with a comment and its branch deleted (every tick regenerates
    those files, and its ledger decisions were read first and are carried in step 3, so nothing is
    lost; dry-run only reports it). A stale one touching
    anything else (data/**) is NEVER closed — jr/memory.py reads a closed PR as a permanent
    rejection of its firmware — so the tick aborts naming it, whether it conflicts, and that it
    needs a human. A PR labelled `jr-review` (jr/review_routing.py) is waiting for the owner ON
    PURPOSE: it is never stuck and never closed, whatever its age; it is listed in the report with
    its age, and at MAX_OPEN_REVIEW_PRS open ones the review-producing stages are skipped (the cap,
    SPEC-jr-review-routing.md). Then the pending index (jr/pending_prs.py): every firmware an open
    tick PR changes, or a tick PR closed unmerged < 30 d ago changed, read from GitHub's own file
    lists — no stage stages it again, record or recipe; an index that may miss a hold (a list at its
    limit, a PR's files not shown whole) aborts like an unreadable one. Last: branch protection on
    `main` requires schema + tests + jr-tests and auto-merge is allowed. Before the PR triage, the CI
    watch (jr/ci_watch.py, SPEC-jr-self-heal.md) reads the required checks of main and the newest tick
    PRs: a cancelled check is re-run once, a failure shared by two tick PRs (or on main) becomes an
    incident in the runner-local store for the operator's heal launcher; it never aborts the tick. Any of these red → the tick ABORTS before touching anything; every
    query failure here fails CLOSED. Protection missing is the one that matters most: without it
    "PR + auto-merge" is direct-to-main under another name.
 2. Worktree — a fresh `git worktree` detached at `origin/main`, outside the repo tree. Every
    read and write below happens there. The clone's checkout is never touched. (jr/publish.py)
    A dry run gets no worktree: it copies the clone's data/, docs/ and jr/*.json into a throwaway
    temp dir (jr/dry_run_tree.py) and runs everything there, so no write can reach the checkout.
    Every writer also honours ctx.dry_run and reports "would write <path>[<field>]" instead; any
    file that still changed in the copy is listed too (and warned about), then the copy is removed.
 3. Memory — expire TTL'd decisions; settle proposed PRs (closed → permanent rejection,
    merged → merged); mark ledger ids now in the catalog as merged; a merged id that vanished
    from the catalog becomes a permanent rejection. (jr/memory.py) Every target an open or closed
    jr-review PR raised becomes a live owner-review decision, so it is not asked again while its
    evidence is unchanged (jr/review_memory.py). The TTL'd decisions every open tick PR committed
    (read in the preflight at each PR's head, before any superseded close) are carried into this
    ledger (memory.carry_decisions), so a PR waiting for the owner never holds them off main. If
    anything merged or was removed, purge the site's catalog cache (POST /api/revalidate, PR 0.5).
 4. Gauge — scripts/data_completion.compute_completion over the worktree's data/.
  5. Allocation — the hourly path splits HOURLY_TRACK_UNITS gauge-driven units between
     Track A (finite backfill) and Track B (firmware drain = admit + board-map) via
     jr/allocator.py (boards < 50%: backfill-heavy; 50–80%: even; above 80%: firmware-heavy
     — bands provisional, Felipe gates them); --track keeps the manual text as the override.
 6. Stages — pluggable `Stage` callables (Phase 3: admission/discovery; Phase 4: board mapping;
    Phase 5: Track A). Each returns the paths it wrote under the worktree. STAGES is empty here.
 7. Guard once — only if something was written: `scripts/validate.py` in the worktree, then the
    CI regression tests. Red → the worktree is discarded, nothing is published, the report says so.
 8. Publish — pathspec-only commit on `jr/tick-…`, push, PR, auto-merge only when the gate is
    real and the risk classifier routes it AUTO; a REVIEW route is labelled `jr-review` and waits
    for the owner. (jr/publish.py, jr/review_routing.py)
 9. Report — ONE line, always, to stdout and Telegram. (jr/report.py)
10. The worktree is removed in `finally`, whatever happened.

Every external effect is injectable (git, gh, gauge, guard, notifier, pr_state, revalidate,
clock) so the whole tick runs under pytest with recorders and never touches git, GitHub, the
network or the real data/ tree.
"""
from __future__ import annotations

import argparse
import contextvars
import fcntl
import json
import re
import os
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

if __name__ == "__main__" and "--dry-run" in sys.argv[1:]:
    sys.dont_write_bytecode = True   # a dry run leaves no byte in the checkout, not even a __pycache__/*.pyc
_JR_DIR = Path(__file__).resolve().parent
if str(_JR_DIR) not in sys.path:
    sys.path.insert(0, str(_JR_DIR))
import ledger   # noqa: E402
import memory   # noqa: E402
import review_refresh  # noqa: E402
import pending_prs  # noqa: E402
import publish  # noqa: E402
import report   # noqa: E402
import allocator  # noqa: E402
import demand_signal  # noqa: E402
import review_routing  # noqa: E402
import steering  # noqa: E402
import yield_ledger  # noqa: E402
import judge_store  # noqa: E402
import lane_yield  # noqa: E402
import admit_progress  # noqa: E402
import ci_watch  # noqa: E402
import review_memory  # noqa: E402
import dry_run_tree  # noqa: E402
from budget import Budget, BudgetExceeded  # noqa: E402

REPO = _JR_DIR.parent
MIN_RATE_LIMIT = 500
STALE_PR_HOURS = 3.0
OPEN_PR_LIMIT = 500   # gh pr list returns 30 by default, newest first: jr-review PRs are the OLDEST open
                      # ones by design, so without a limit they would fall off the list and escape the cap
TICK_BRANCH_PREFIX = pending_prs.TICK_BRANCH_PREFIX
TICK_LOCK_NAME = "jr-tick-run.lock"   # NOT scripts/jr-tick.sh's jr-tick.lock: its `flock` holds that
                                      # file for the tick's whole life, so re-locking it would always fail
DEFAULT_TICK_LOCK = Path(tempfile.gettempdir()) / TICK_LOCK_NAME   # outside the repo tree
TOPICS_PER_TICK = 2   # jr/stage_admit_topics.py: fixed, tiny budget — independent of the allocator
                      # split, so the GitHub-topics source keeps the catalog growing after the
                      # launcher pool (stage_admit) drained, without competing for the hourly
                      # firmware/backfill split (SPEC-data-completion.md).


class TickAbort(RuntimeError):
    """A preflight or guard verdict that stops the tick. Reported, never raised out of run_tick."""


# --- stage protocol ----------------------------------------------------------------------------

@dataclass
class TickContext:
    """What a stage gets: where to write (the worktree root), the ledger path inside it, a
    counted `gh`, the clock, and the budget. Stages write ONLY under `root` and return the paths
    they wrote relative to it."""
    root: Path
    ledger_path: Path
    now: datetime
    gh: Callable
    git: Callable
    budget: Budget
    dry_run: bool
    env: dict
    pending: pending_prs.PendingIndex = pending_prs.EMPTY   # firmware an open or vetoed tick PR holds: never staged


@dataclass
class StageResult:
    name: str
    paths: list = field(default_factory=list)      # repo-relative paths written under ctx.root
    summary: str = ""
    needs_human: bool = False
    admitted: int = 0
    rejects: dict = field(default_factory=dict)    # reason -> count
    items: list = field(default_factory=list)      # structured facts per proposed record, for the PR body's verdict
    review: list = field(default_factory=list)     # repos the owner must judge: {"id", "repo", "kind", "url", "why"}
    would_write: list = field(default_factory=list)  # dry-run only: {"path", "field", "value"} a real run would write
    backlog: int | None = None                     # admit only: undecided launcher repos at the start of the stage
    produced: int = 0                              # yield ledger: records/recipes/fields this stage wrote (0 → `admitted`)
    counts: dict = field(default_factory=dict)     # yield ledger: the stage's own counters (filled, skipped, cooling, …)


Stage = Callable[[TickContext], StageResult]
REFRESH_MAX = 2   # review PRs refreshed per tick (SPEC-jr-review-routing.md §8)
STAGES: list = []   # extra stages appended by hand; the hourly content stages come from hourly_stages()


_ADMIT_DECIDED: contextvars.ContextVar = contextvars.ContextVar("admit_decided", default=None)


def admit_decided() -> int | None:
    """How many repos the admit stage newly decided this tick, for the admit watcher to read during its call (None
    outside the call, or when the stage reported no count). The count travels beside the call, not in it: the call
    stays the four positional arguments every watcher accepts, so no watcher, however wrapped, loses its nudge to an
    argument it cannot take (reviews of #2896)."""
    return _ADMIT_DECIDED.get()


def hourly_stages(split: dict) -> list:
    """The content stages of the HOURLY path, from the allocator's split (SPEC-data-completion.md):

    Track A — finite backfill (jr/stage_backfill): fill missing cited board fields; the only
    work that raises the boards-completion gauge. Runs FIRST.
    Track B — infinite firmware drain: admit new firmware (jr/stage_admit) THEN map its boards
    (jr/stage_boardmap). Admit runs before boardmap so a freshly admitted firmware's one recipe
    is widened in the same tick and the guard never sees an orphan.
    Topics — a THIRD, additive firmware source (jr/stage_admit_topics, GitHub topic search):
    keeps the catalog growing after the launcher pool (Track B's admit) drained (DECISION-LOG.md).
    Fixed at TOPICS_PER_TICK, outside the allocator's split — it never competes with Track A/B for
    units, and runs after boardmap so an admitted topics firmware's widening waits for its
    own next tick (mirrors admit/boardmap ordering being the ONE thing that matters within a track,
    not across tracks). GitHub counts are refreshed separately by runtime_popularity.py;
    the hourly tick does not write count updates into catalog records.

    `split` is {"backfill": n, "firmware": m}. The firmware units are shared admit≈boardmap
    (boardmap takes the odd one), and admit's call_share is its fraction of the firmware units."""
    out = []
    bf = int(split.get("backfill") or 0)
    fw = int(split.get("firmware") or 0)
    if bf:
        import stage_backfill
        import platformio_link
        backfill = lambda ctx, n=bf: stage_backfill.run(ctx, budget=n, link_get=platformio_link._get)   # noqa: E731
        backfill.firmware_free = True     # writes data/boards only; never reads a firmware hold
        backfill.produces_review = False  # its boards go to the -bf jr-data PR (jr-data-merge), never a review PR
        out.append(backfill)
    if fw:
        import stage_admit
        import stage_boardmap
        adm = fw // 2
        bmap = fw - adm                                   # boardmap takes the odd unit
        if adm:
            share = adm / fw                              # admit's slice of the firmware call budget
            out.append(lambda ctx, n=adm, s=share: stage_admit.run(ctx, budget=n, call_share=s))
        if bmap:
            out.append(lambda ctx, n=bmap: stage_boardmap.run(ctx, budget=n))
    import stage_admit_topics
    out.append(lambda ctx: stage_admit_topics.run(ctx, budget=TOPICS_PER_TICK))
    return out


# --- defaults for the injectable effects -------------------------------------------------------

def default_gauge(data_dir: Path) -> dict:
    sys.path.insert(0, str(REPO / "scripts"))
    import data_completion  # noqa: E402
    return data_completion.compute_completion(str(data_dir))


def default_snapshot(root: Path, date_str: str):
    """Write the daily data-quality trend (SPEC-data-trend.md) into the worktree and return
    (row, delta, paths). A REPORT, never a gate; the tick calls it best-effort."""
    import data_snapshot  # noqa: E402  (jr/ is already on sys.path)
    row, delta = data_snapshot.write_snapshot(root, date_str)
    return row, delta, data_snapshot.snapshot_paths(date_str)


def guard_env(root: Path, base: dict | None = None) -> dict:
    """The environment that makes esp_atlas_core look at the WORKTREE. Without it the editable
    install resolves `esp_atlas_core` to the clone's checkout and `paths.py` to the clone's
    data/, so the guard would validate the wrong tree while claiming to test this one."""
    env = dict(os.environ if base is None else base)
    env["ESP_ATLAS_REPO_ROOT"] = str(root)
    src = str(root / "apps" / "core" / "src")
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def default_guard(root: Path) -> dict:
    """validate.py against the worktree's code AND data (see guard_env), never the clone's.

    The three CI regression files (coverage matrix, examples, intent oracle) run here only when
    JR_GUARD_TESTS=1: measured at 167 s of CPU on a laptop (examples alone 97 s), which on the
    Pi means minutes at full load every hour the tick writes, on a box that runs at its thermal
    warn line — and CI runs the same files as required checks before anything can merge, so a
    red PR simply does not merge. Belt-and-braces stays available, off by default."""
    env = guard_env(root)
    v = subprocess.run([sys.executable, "scripts/validate.py"], cwd=root, capture_output=True,
                       text=True, timeout=300, env=env)
    if v.returncode != 0:
        return {"ok": False, "output": (v.stdout + v.stderr).strip()[-2000:]}
    if os.environ.get("JR_GUARD_TESTS", "0") != "1":
        return {"ok": True, "output": (v.stdout + v.stderr).strip()[-2000:] + "\n(guard tests skipped: JR_GUARD_TESTS!=1; CI runs them)"}
    t = subprocess.run([sys.executable, "-m", "pytest", "apps/core/tests/test_coverage_matrix.py",
                        "apps/core/tests/test_examples.py", "apps/core/tests/test_intent_oracle.py", "-q"],
                       cwd=root, capture_output=True, text=True, timeout=600, env=env)
    return {"ok": t.returncode == 0, "output": (t.stdout + t.stderr).strip()[-2000:]}


def default_notifier(text: str) -> dict:
    import notify
    return notify.send_telegram(text)


def default_home_order(root: Path, today_str: str) -> str | None:
    """The weekly home card order (jr/home_order.py); the written path, or None when not due."""
    import home_order  # noqa: E402  (jr/ is already on sys.path)
    return home_order.maybe_write(root, today_str)


def default_recipes_seen(root: Path, today_str: str) -> str | None:
    """The recipes' first-seen dates for the newsletter digest (jr/recipes_seen.py); the written path, or None."""
    import recipes_seen  # noqa: E402  (jr/ is already on sys.path)
    return recipes_seen.update(root, today_str)


def default_demand(root: Path, today_str: str) -> dict | None:
    """Read the latest committed demand snapshot from the worktree's docs/demand/
    (SPEC-demand-steering.md). READ-ONLY: the tick never runs demand.py (that needs the composio
    venv the tick lacks) — it only reads what demand.py already committed. None when absent."""
    return demand_signal.load_latest(root / "docs" / "demand", today_str)


# --- preflight ---------------------------------------------------------------------------------

def _rate_limit_remaining(gh) -> int | None:
    p = gh("api", "rate_limit", "-q", ".resources.core.remaining")
    if getattr(p, "returncode", 1) != 0:
        return None
    try:
        return int((p.stdout or "").strip())
    except (ValueError, AttributeError):
        return None


BOOKKEEPING_FILES = review_routing.BOOKKEEPING_FILES     # one definition: the classifier's AUTO list
BOOKKEEPING_DIRS = review_routing.BOOKKEEPING_DIRS
SUPERSEDED_COMMENT = ("Superseded by later Jr ticks. This PR only touched tick bookkeeping "
                      "(jr/proposed_ledger.json, jr/board_cooldown.json, docs/telemetry/**), which later ticks regenerate "
                      "(a dropped board cooldown is re-derived the next time that board fails), and its ledger decisions were "
                      "carried into the next tick first, so closing it loses nothing. Closed automatically by "
                      "the jr/tick.py preflight.")


def _list_open_prs_once(gh) -> list | None:
    p = gh("pr", "list", "--state", "open", "--limit", str(OPEN_PR_LIMIT),
           "--json", f"number,createdAt,headRefName,mergeable,labels,autoMergeRequest,{pending_prs.PR_LIST_FIELDS}")
    if getattr(p, "returncode", 1) != 0:
        return None
    try:
        prs = json.loads(p.stdout or "[]")
    except json.JSONDecodeError:
        return None
    return [pr for pr in prs if isinstance(pr, dict)] if isinstance(prs, list) else None


def _list_open_prs(gh) -> list | None:
    """Every open PR with its age, mergeability, labels and changed files, or None when the query
    itself fails — fail CLOSED, like the rate-limit probe: a tick that cannot see its own PRs must not
    open another. The files feed jr/pending_prs.py: what an open tick PR holds is never staged again.
    GitHub computes `mergeable` lazily (2026-11-19: the first listing after main moved read UNKNOWN for 17 of
    25 PRs, so review_refresh never saw #1835/#1836 conflicting for 14 h): a listing with UNKNOWN in it is
    read again, a bounded number of times (jr/chores.list_settled). A failed re-read keeps the first answer."""
    import chores
    return chores.list_settled(lambda: _list_open_prs_once(gh), lambda pr: pr.get("mergeable") == "UNKNOWN")


def _pr_age_hours(pr: dict, now: datetime) -> float | None:
    try:
        created = datetime.fromisoformat(str(pr.get("createdAt", "")).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (now - created).total_seconds() / 3600


_is_bookkeeping = review_routing.is_bookkeeping


def _open_review_prs(prs: list, now: datetime) -> list[dict]:
    """The open jr-review PRs (any branch) for the owner's list: number, branch, age, conflict."""
    out = []
    for pr in prs:
        if review_routing.has_review_label(pr):
            age = _pr_age_hours(pr, now)
            out.append({"number": pr.get("number"), "headRefName": pr.get("headRefName"),
                        "createdAt": pr.get("createdAt"), "age_hours": None if age is None else round(age, 1),
                        "conflicting": pr.get("mergeable") == "CONFLICTING"})
    return out


def _pr_changed_paths(gh, number) -> list[str]:
    """The paths a PR changes. Raises TickAbort on any gh/parse failure: deciding whether a PR may
    be closed on a guess is exactly what must never happen."""
    p = gh("pr", "view", str(number), "--json", "files")
    try:
        if getattr(p, "returncode", 1) != 0:
            raise ValueError("gh failed")
        files = json.loads(p.stdout or "{}").get("files") or []
        return [str(f["path"]) for f in files]
    except (ValueError, AttributeError, KeyError, TypeError):
        raise TickAbort(f"gh pr view #{number} files failed (cannot tell whether it is superseded)") from None


def _triage_tick_prs(gh, prs: list, now: datetime, hours: float) -> tuple[list, list]:
    """Split the open tick PRs that need attention into (superseded, stuck).

    Only a CONFLICTING or stale (> `hours`) PR is looked at. One whose changed files are ALL
    bookkeeping is superseded: a later tick already rewrote those files, so it can be closed.
    A stale one that touches anything else (data/**, …) is stuck and needs a human — it is NEVER
    closed here, because jr/memory.py reads a closed proposed PR as a PERMANENT rejection of its
    firmware. A young conflicting content PR is left alone until it goes stale. A PR labelled
    jr-review is skipped outright: it waits for the owner by design, so it is neither."""
    superseded, stuck = [], []
    for pr in prs:
        if review_routing.has_review_label(pr):
            continue
        # a coordinator-owned data PR (jr-data: backfills, build-target facts) is jr-data-merge's to merge or time
        # out; it never halts the tick (root-cause plan step 4, 2026-11-26)
        if any((l or {}).get("name") == BACKFILL_LABEL for l in pr.get("labels") or []):
            continue
        age = _pr_age_hours(pr, now)
        is_stale = age is not None and age > hours
        conflicting = pr.get("mergeable") == "CONFLICTING"
        if not (is_stale or conflicting):
            continue
        paths = _pr_changed_paths(gh, pr.get("number"))
        if paths and all(_is_bookkeeping(p) for p in paths):
            superseded.append(pr)
        elif is_stale and "autoMergeRequest" in pr and not pr.get("autoMergeRequest"):
            # held back: publish never armed its auto-merge (switch, trust, protection, deletions). jr-data-merge
            # owns it and closes it as a re-queue (slice 2 PR C, 2026-11-29); it never halts the tick
            continue
        elif is_stale:
            stuck.append({**pr, "content": [p for p in paths if not _is_bookkeeping(p)]})
    return superseded, stuck


def work_audit(receipts_path: Path) -> dict:
    """{class: {state: count}} over main's demand receipts (jr/research_work.class_of); {} without a file."""
    import research_work as rw
    if not Path(receipts_path).is_file():
        return {}
    doc = json.loads(Path(receipts_path).read_text(encoding="utf-8"))
    out: dict = {}
    for rec in doc.get("receipts") or []:
        if not isinstance(rec, dict):
            continue
        cls = rw.class_of(rec.get("source"))
        state = str(rec.get("state") or "?")
        out.setdefault(cls, {})
        out[cls][state] = out[cls].get(state, 0) + 1
    return out


def default_stall_watcher(stall: dict | None, yields: dict | None, stages: list, rejects: dict, now: datetime,
                          dry_run: bool) -> dict:
    """The stall watch (SPEC-jr-self-heal.md §1b): the same runner-local incident store as the CI watch."""
    state = Path(os.environ["JR_HEAL_STATE"]) if os.environ.get("JR_HEAL_STATE") else ci_watch.DEFAULT_STATE
    return ci_watch.stall_watch(ci_watch.Store(state), stall, yields, now.isoformat(), dry_run=dry_run,
                                stages=stages, rejects=rejects)


def default_abort_watcher(reason: str | None, now: datetime, dry_run: bool) -> dict:
    """The abort watch (SPEC-jr-self-heal.md §1c): the same runner-local incident store as the CI watch."""
    state = Path(os.environ["JR_HEAL_STATE"]) if os.environ.get("JR_HEAL_STATE") else ci_watch.DEFAULT_STATE
    return ci_watch.abort_watch(ci_watch.Store(state), reason, now.isoformat(), dry_run=dry_run)


def _note_abort_watch(r: report.TickReport) -> None:
    w = r.abort_watch
    if not w:
        return
    if w.get("status") != "ok":
        r.warnings.append(f"abort watch unavailable: {w.get('why')}")
        return
    for i in w.get("incidents") or []:
        r.warnings.append(f"abort incident {i}: the same abort twice in a row; the heal delegate gets it")
    for i in w.get("resolved") or []:
        r.warnings.append(f"abort incident {i} resolved")

def default_lab_queue(root: Path, now: datetime, dry_run: bool) -> bool:
    """The hardware lab's queue, once a UTC day (jr/lab/feeder.py). True when docs/lab/queue.json changed."""
    from lab import feeder as lab_feeder
    return lab_feeder.maybe_write(root, now, dry_run=dry_run)


def default_chores_runner(gh, now: datetime, dry_run: bool) -> dict:
    """The chores (SPEC-jr-self-heal.md §1d): the same runner-local incident store as the CI watch."""
    import chores
    state = Path(os.environ["JR_HEAL_STATE"]) if os.environ.get("JR_HEAL_STATE") else ci_watch.DEFAULT_STATE
    slug = os.environ.get("JR_REPO_SLUG") or "fcavalcantirj/esp-atlas"
    return chores.run(gh, ci_watch.Store(state), now.isoformat(), slug=slug, dry_run=dry_run)


def _note_stall_watch(r: report.TickReport) -> None:
    w = r.stall_watch
    if not w:
        return
    if w.get("status") != "ok":
        r.warnings.append(f"stall watch unavailable: {w.get('why')}")
        return
    for i in w.get("incidents") or []:
        r.warnings.append(f"stall incident {i}: a lane produced nothing over the stall window; the heal delegate gets it")
    for would in w.get("would") or []:
        r.warnings.append(f"would {would}")
    for i in w.get("resolved") or []:
        r.warnings.append(f"stall incident {i} resolved")


def default_ci_watcher(gh, slug: str, now: datetime, dry_run: bool) -> dict:
    """The hourly CI watch: incidents go to the runner-local store (JR_HEAL_STATE overrides)."""
    state = Path(os.environ["JR_HEAL_STATE"]) if os.environ.get("JR_HEAL_STATE") else ci_watch.DEFAULT_STATE
    return ci_watch.watch(gh, slug, ci_watch.Store(state), now.isoformat(), dry_run=dry_run)


def default_admit_watcher(backlog: int, where: str, now: datetime, dry_run: bool) -> dict:
    """The admit stall alarm (jr/admit_progress.py) with this tick's `admit_decided()`: runner-local state,
    JR_ADMIT_STATE overrides."""
    state = Path(os.environ["JR_ADMIT_STATE"]) if os.environ.get("JR_ADMIT_STATE") else admit_progress.DEFAULT_STATE
    return admit_progress.watch(admit_progress.Store(state), backlog, where, now.isoformat(), dry_run=dry_run,
                                decided=admit_decided())


def _note_ci_watch(r: report.TickReport) -> None:
    w = r.ci_watch
    if w.get("status") != "ok":
        r.warnings.append(f"ci_watch unavailable: {w.get('why')}")
    elif w.get("verdict") == "incident":
        r.warnings.append(f"CI incident {w.get('incident') or w.get('would')}: a required check is red outside any PR")
    elif w.get("verdict") == "rerun":
        r.warnings.append(f"CI rerun {w.get('rerun') or w.get('would')}")


def _close_superseded(gh, pr: dict) -> None:
    n = pr.get("number")
    p = gh("pr", "close", str(n), "--comment", SUPERSEDED_COMMENT, "--delete-branch")
    if getattr(p, "returncode", 1) != 0:
        raise TickAbort(f"gh pr close #{n} failed (superseded bookkeeping PR still open)")


def _stuck_message(pr: dict, hours: float) -> str:
    state = "conflicting" if pr.get("mergeable") == "CONFLICTING" else "not conflicting"
    content = pr.get("content") or []
    touches = (f"touches {', '.join(content[:3])}" + (" …" if len(content) > 3 else "")) if content \
        else "lists no changed files"
    return (f"a Jr tick PR has been open > {hours:g} h: #{pr.get('number')} ({pr.get('headRefName')})"
            f" · {state} · {touches} — needs a human (closing it rejects its firmware permanently)")


_BOARD_MD = re.compile(r"^data/boards/[^/]+/[^/]+/board\.md$")
BACKFILL_LABEL = "jr-data"


def default_backfill_publisher(root: Path, paths: list, *, now, git, gh, slug, protection) -> dict:
    """Publish the backfilled board files as their own PR (`jr/tick-<stamp>-bf`, label jr-data, no ledger, never
    armed: jr-data-merge owns the merge), from a fresh worktree at origin/main. One open backfill PR at a time:
    while one is open, this tick's backfill waits (the same boards are proposed again later, never twice at once)."""
    p = gh("pr", "list", "--state", "open", "--label", BACKFILL_LABEL, "--json", "headRefName")
    try:
        open_bf = [x for x in json.loads(getattr(p, "stdout", "") or "[]") if str(x.get("headRefName", "")).endswith("-bf")]
    except json.JSONDecodeError:
        return {"skipped": "open backfill PRs unreadable"}
    if getattr(p, "returncode", 1) != 0:
        return {"skipped": "open backfill PRs unreadable"}
    if open_bf:
        return {"skipped": f"backfill PR {open_bf[0].get('headRefName')} still open"}
    wt2 = publish.add_worktree(git)
    try:
        import board_backfill
        kept = []
        for rel in paths:
            dst = Path(wt2.path) / rel
            base = dst.read_text(encoding="utf-8") if dst.exists() else ""
            text = board_backfill.gated_only(base, (Path(root) / rel).read_text(encoding="utf-8"))
            if text is None:                       # nothing the trusted check accepts: never published
                continue
            dst.write_text(text, encoding="utf-8")
            kept.append(rel)
        if not kept:
            return {"skipped": "no gated field to publish"}
        paths = kept
        stamp = now.strftime("%Y%m%d-%H%M")
        res = publish.publish(wt2, list(paths), f"feat(jr): backfill {len(paths)} board(s) {stamp}",
                              "Board fields backfilled by Jr's resolvers. Re-derived by the trusted `claims` check "
                              "(backfill kind); merged by jr-data-merge, never by hand.\n",
                              git=git, gh=gh, now=now, repo_slug=slug, protection=protection,
                              branch=f"jr/tick-{stamp}-bf", auto_merge=False, include_ledger=False,
                              owner_label=BACKFILL_LABEL)
        return res.as_dict()
    finally:
        publish.remove_worktree(wt2, git=git)


def _acquire_tick_lock(path: Path):
    """An exclusive, non-blocking flock so two real ticks can never overlap (incident 2026-10-09:
    the 23:52 and 00:00 ticks both rewrote the bookkeeping and #785 deadlocked). Returns the open
    handle; closing it releases the lock. Held → TickAbort; unopenable → TickAbort (fail closed)."""
    try:
        fh = open(path, "a+")
    except OSError as e:
        raise TickAbort(f"cannot open tick lock {path}: {e}") from None
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        raise TickAbort(f"another tick is running (lock held: {path})") from None
    return fh


def _release_tick_lock(fh) -> None:
    try:
        fcntl.flock(fh, fcntl.LOCK_UN)
    finally:
        fh.close()


def _repo_slug(git) -> str:
    p = git("remote", "get-url", "origin")
    return publish.owner_repo((getattr(p, "stdout", "") or "").strip())


# --- open-PR ledger hydration ------------------------------------------------------------------
# A tick starts from a fresh worktree detached at origin/main (jr/publish.py), so it reads main's
# committed jr/proposed_ledger.json — which does NOT carry the `proposed` entries an un-merged
# tick PR recorded on its OWN branch. Without hydrating those, jr/stage_admit's dedup gate cannot
# see firmware already sitting in an open PR and re-authors it, opening a DUPLICATE PR one hour
# later (observed live: #158/#159 and #162/#163 were identical re-proposals). Firmware ids come
# from the changed-file paths of every currently-open Jr tick PR.

def _open_tick_prs(gh) -> list:
    """The open Jr tick PRs (pending_prs.eligible: the Jr bot's own, from this repository). Best-effort:
    [] on any gh/parse failure (the stale-PR preflight already fails CLOSED on a pr-list failure, so
    this only re-reads it)."""
    p = gh("pr", "list", "--state", "open", "--json", "number,headRefName,author,isCrossRepository")
    if getattr(p, "returncode", 1) != 0:
        return []
    try:
        prs = json.loads(p.stdout or "[]")
    except json.JSONDecodeError:
        return []
    return [pr for pr in prs if isinstance(pr, dict) and pending_prs.eligible(pr)]


def _owner_repo_from_url(url: str) -> str:
    """'owner/repo' from a firmware.md `url:`, lowercased EXACTLY as jr/drain.py keys it
    (drain._owner_repo): strip the github.com prefix, take the first two path segments, lowercase.
    So the ledger's by_repo key aligns with the drain's ledger.is_blocked(repo=...) lookup."""
    fn = (url or "").strip().rstrip("/").replace("https://github.com/", "").lower()
    return "/".join(fn.split("/")[:2])


def _github_repo_id(gh, repo: str) -> int | None:
    """GitHub's numeric id for owner/repo (a rename's redirect followed), or None. Best-effort: any failure,
    including a spent budget, answers None and the reconciliation decides nothing for that record."""
    try:
        p = gh("api", f"repos/{repo}")
        meta = json.loads(getattr(p, "stdout", "") or "") if getattr(p, "returncode", 1) == 0 else None
    except Exception:  # noqa: BLE001
        return None
    return meta["id"] if isinstance(meta, dict) and type(meta.get("id")) is int else None


def _catalog_sources(firmware_dir: Path) -> dict[str, str]:
    """{firmware id: owner/repo} for every data/firmware/<id>/firmware.md whose `url:` is a GitHub
    repository, keyed as _owner_repo_from_url keys it. An unreadable record names no source."""
    from esp_atlas_core import frontmatter
    out = {}
    for md in sorted(Path(firmware_dir).glob("*/firmware.md")):
        try:
            fm, _ = frontmatter.parse_frontmatter_text(md.read_text())
        except Exception:  # noqa: BLE001 — one bad record must not stop the reconciliation
            continue
        url = str((fm or {}).get("url") or "")
        if url.startswith("https://github.com/") and len(_owner_repo_from_url(url).split("/")) == 2:
            out[md.parent.name] = _owner_repo_from_url(url)
    return out


def _pr_firmware_repo(gh, repo_slug, head_ref, fid) -> str | None:
    """The REAL owner/repo of firmware `fid` in an open PR, from data/firmware/<fid>/firmware.md's
    `url:` frontmatter read at the PR's head ref. Without this the ledger would key the firmware by
    id-as-repo and the drain's repo-based dedup (ledger.is_blocked(repo=owner/repo)) would miss it,
    re-proposing the same repo every tick (the duplicate-PR bug). None when the file is absent (a
    recipe-only id whose firmware is already catalogued — already deduped by catalogued_repos), when
    it carries no `url`, or on any fetch/parse failure. Never raises."""
    path = f"data/firmware/{fid}/firmware.md"
    p = gh("api", f"repos/{repo_slug}/contents/{path}?ref={head_ref}", "-q", ".content")
    if getattr(p, "returncode", 1) != 0 or not (getattr(p, "stdout", "") or "").strip():
        return None
    try:
        import base64
        from esp_atlas_core import frontmatter
        text = base64.b64decode(p.stdout.strip()).decode("utf-8", "ignore")
        fm, _ = frontmatter.parse_frontmatter_text(text)
    except Exception:  # noqa: BLE001 — a bad/absent file must not abort hydration
        return None
    url = (fm or {}).get("url")
    if not url:
        return None
    return _owner_repo_from_url(url) or None


def _pr_firmware_ids(gh, number) -> list[str]:
    """The firmware ids a PR touches, from its changed-file paths: data/firmware/<id>/… and
    data/recipes/<board>__<id>/… (a recipe alone still names the firmware it maps). Best-effort."""
    p = gh("pr", "view", str(number), "--json", "files")
    if getattr(p, "returncode", 1) != 0:
        return []
    try:
        data = json.loads(p.stdout or "{}")
    except json.JSONDecodeError:
        return []
    return sorted(pending_prs.firmware_ids(str(f.get("path") or "") for f in (data.get("files") or [])
                                           if isinstance(f, dict)))


def _hydrated_identity(fid, read_repo, hold, pr_ref) -> tuple[str, int | None]:
    """(owner/repo, repo id) hydration records for `fid` in open PR `pr_ref`. The id pending_prs verified
    rides only with the source it verified it for at the PR's pinned head (`hold.repo`): `read_repo` was
    read at the mutable branch, which may have moved since — naming another repository it records no id
    (unknown), never the old one. Unreadable, the verified pair itself; unverified, no id at all."""
    verified = (hold is not None and hold.state == pending_prs.OPEN and hold.pr_ref == pr_ref
                and hold.repo_id is not None and bool(hold.repo))
    if not verified:
        return read_repo or fid, None
    if read_repo is None:
        return hold.repo, hold.repo_id
    return read_repo, hold.repo_id if read_repo == hold.repo else None


def hydrate_open_pr_ledger(gh, now, ledger_path, repo_slug=None, pending=None, open_prs=None) -> list[str]:
    """Mark every firmware id in an OPEN Jr tick PR as `proposed` in the worktree ledger, keyed by
    the REAL owner/repo, so BOTH dedup gates see firmware already awaiting merge (the duplicate-PR
    fix; see the note above). stage_admit dedups by firmware id, but the firmware DRAIN's prefilter
    (jr/drain.py) dedups by owner/repo — ledger.is_blocked(repo=owner/repo). Recovering the repo
    from each firmware.md's `url:` (read at the PR's head ref) and passing it to record_proposed
    populates the by_repo index too, so the drain skips the open-PR repo instead of re-proposing it.

    Uses the existing memory.record_proposed API — no new persistence format — which REFUSES to
    downgrade a `merged` or (permanently) `rejected` record, so a human veto or an already-merged id
    is never turned back into a fresh proposal.

    FALLBACK: if the firmware.md can't be read or has no `url` (a recipe-only id whose firmware is
    already merged/catalogued — already deduped by catalogued_repos), the id stands in for the repo,
    the pre-fix behavior, so nothing regresses. Each PR/id is wrapped so one bad fetch can't abort
    hydration. `repo_slug` is the esp-atlas repo the contents API reads (None → id-as-repo for all).
    `pending` (jr/pending_prs.py's index) supplies the GitHub repository id the ledger committed at
    THIS open PR's head verified (never another PR's, never a body marker's claim), so the ledger's
    by_repo_id gate also holds the repository after an upstream rename — only alongside the source it
    was verified for (`_hydrated_identity`): a branch moved since to another source records no id.
    `open_prs` is the tick's own preflight snapshot (None: re-listed); either way only an eligible PR
    (pending_prs.eligible) is hydrated — a foreign-author or fork jr/tick-* PR marks nothing proposed.
    Returns the ids hydrated."""
    hydrated = []
    prs = _open_tick_prs(gh) if open_prs is None else [pr for pr in open_prs if pending_prs.eligible(pr)]
    for pr in prs:
        n = pr.get("number")
        head_ref = pr.get("headRefName")
        for fid in _pr_firmware_ids(gh, n):
            repo = None
            if repo_slug and head_ref:
                try:
                    repo = _pr_firmware_repo(gh, repo_slug, head_ref, fid)
                except Exception:  # noqa: BLE001 — one bad fetch must not abort hydration
                    repo = None
            repo, repo_id = _hydrated_identity(fid, repo, (pending or pending_prs.EMPTY).hold(fid), f"#{n}")
            memory.record_proposed(fid, repo, repo_id=repo_id, pr_ref=f"#{n}", path=ledger_path, now=now)
            hydrated.append(fid)
    return hydrated


def _open_pr_ledgers(gh, slug, prs) -> tuple[list, list[str]]:
    """([(pr_ref, by_id)], warnings): the ledger each eligible open tick PR committed, read raw at its
    pinned head (headRefOid) — one call per PR, and only for a PR that changes that ledger. The input
    to memory.carry_decisions: a jr-review PR waits for the owner and a superseded bookkeeping PR is
    closed, and either way the decisions it recorded would never reach main. Called in the preflight
    BEFORE any superseded PR is closed, so nothing depends on a deleted branch. Best-effort: a PR whose
    ledger cannot be read is a warning (its decisions are re-made, as before), never an abort."""
    sources, warnings = [], []
    for pr in sorted((pr for pr in prs if pending_prs.eligible(pr)), key=lambda pr: pr.get("number") or 0):
        n, oid = pr.get("number"), pr.get("headRefOid")
        paths = [f.get("path") for f in (pr.get("files") or []) if isinstance(f, dict)]
        if pending_prs.LEDGER_PATH not in paths:
            continue
        try:
            if not slug or not isinstance(oid, str) or not oid:
                raise ValueError("no pinned head")
            p = gh("api", "-H", pending_prs.RAW_MEDIA, f"repos/{slug}/contents/{pending_prs.LEDGER_PATH}?ref={oid}")
            if getattr(p, "returncode", 1) != 0:
                raise ValueError("gh api failed")
            by_id = json.loads(getattr(p, "stdout", "") or "").get("by_id")
            if not isinstance(by_id, dict):
                raise ValueError("no by_id")
            sources.append((f"#{n}", by_id))
        except Exception as e:  # noqa: BLE001 — one PR's ledger must never abort the tick
            warnings.append(f"open-PR decisions from #{n} unreadable: {type(e).__name__}: {e}")
    return sources, warnings


# --- dry run -----------------------------------------------------------------------------------

def _ledger_changes(before: dict, ledger_path: Path) -> list[dict]:
    """Dry-run: the ledger records the memory step changed in the throwaway copy, as would-be
    writes [{"path", "field": "by_id.<id>", "value": <new status>}]."""
    after = memory.load(ledger_path)["by_id"]
    return [{"path": memory.LEDGER_RELPATH, "field": f"by_id.{fid}", "value": rec.get("status")}
            for fid, rec in sorted(after.items()) if before.get(fid) != rec]


def _dry_run_strays(r: report.TickReport, baseline: dict, scratch: Path) -> None:
    """Files created, changed or deleted in the throwaway copy since `baseline` (taken after the
    memory step, the one step that writes the copy on purpose): a writer that ignored ctx.dry_run.
    The copy absorbed it; the report warns, and lists the file if no writer declared it."""
    declared = {w.get("path") for w in r.would_write}
    for p, what in dry_run_tree.changed(baseline, scratch):
        r.warnings.append(f"dry-run: {p} was {what} by a step that ignores dry-run (throwaway copy only)")
        if p not in declared:
            r.dry_writes.append({"path": p, "field": "*" if what == "written" else "(deleted)", "value": None})


# --- the tick ----------------------------------------------------------------------------------

def run_tick(*, dry_run: bool = False, git=publish.default_git, gh=publish.default_gh,
             now: datetime | None = None, env: dict | None = None, stages: list | None = None,
             gauge=default_gauge, guard=default_guard, notifier=default_notifier,
             snapshot=default_snapshot, demand=default_demand, home_order: Callable | None = None,
             recipes_seen: Callable | None = None,
             pr_state=None, revalidate=publish.revalidate_catalog, budget: Budget | None = None,
             repo_slug: str | None = None, min_rate_limit: int = MIN_RATE_LIMIT,
             stale_pr_hours: float = STALE_PR_HOURS, telegram: bool = True,
             auto_merge: bool = True, lock_path: Path | None = None,
             review_cap: int = review_routing.MAX_OPEN_REVIEW_PRS,
             ci_watcher: Callable | None = None,
             stall_watcher: Callable | None = None,
             admit_watcher: Callable | None = None,
             abort_watcher: Callable | None = None,
             refresher: Callable | None = None,
             backfill_publisher: Callable | None = None,
             chores_runner: Callable | None = None,
             lab_queue: Callable | None = None) -> report.TickReport:
    now = now or datetime.now(timezone.utc)
    env = os.environ if env is None else env
    budget = budget or Budget()
    gh_c = budget.wrap(gh)
    r = report.TickReport(when=now, dry_run=dry_run)
    hourly = stages is None   # the hourly path: gauge-driven split; --track overrides it
    stages = STAGES if hourly else stages
    wt = lock = scratch = None
    baseline: dict = {}
    tick_prs: list = []
    try:
        # 1. preflight
        if not dry_run:
            lock = _acquire_tick_lock(lock_path or DEFAULT_TICK_LOCK)
        remaining = _rate_limit_remaining(gh_c)
        if remaining is None:
            raise TickAbort("gh unavailable (rate_limit query failed)")
        if remaining < min_rate_limit:
            raise TickAbort(f"GitHub rate limit low: {remaining} < {min_rate_limit}")
        open_prs = _list_open_prs(gh_c)
        if open_prs is None:
            raise TickAbort("gh pr list failed (cannot see open Jr PRs)")
        r.review_prs = _open_review_prs(open_prs, now)
        r.review_cap = review_cap          # the queue line prints the count the cap check (5b) uses
        slug = repo_slug or _repo_slug(git)
        if ci_watcher is not None:      # SPEC-jr-self-heal.md: before anything that may abort; never aborts
            r.ci_watch = ci_watcher(gh_c, slug, now, dry_run) or {}
            _note_ci_watch(r)
        # Only the Jr bot's own same-repo tick PR is triaged, closed or hydrated: anyone can name a
        # fork's branch jr/tick-*, and pending_prs.eligible is the one rule for all of them (R2j).
        tick_prs = [pr for pr in open_prs if pending_prs.eligible(pr)]
        # Before any close: the decisions every open tick PR committed (memory.carry_decisions, step 3).
        open_pr_ledgers, carry_warnings = _open_pr_ledgers(gh_c, slug, tick_prs)
        r.warnings += carry_warnings
        open_pr_yield, yield_warnings = yield_ledger.open_pr_rows(gh_c, slug, tick_prs)   # a producing tick's row
        r.warnings += yield_warnings                                                       # waits in its review PR
        superseded, stuck = _triage_tick_prs(gh_c, tick_prs, now, stale_pr_hours)
        for pr in superseded:
            if dry_run:
                r.warnings.append(f"would close superseded bookkeeping-only tick PR #{pr.get('number')}")
            else:
                _close_superseded(gh_c, pr)
                r.warnings.append(f"closed superseded bookkeeping-only tick PR #{pr.get('number')}")
        # a stale CONFLICTING PR first goes to the same refresher the jr-review PRs use (bookkeeping-only conflicts,
        # bot-only commits, catalog files byte-identical); only one it cannot clear is stuck (2026-11-25, #2081)
        if stuck and refresher is not None:
            still = []
            for pr in stuck:
                if pr.get("mergeable") == "CONFLICTING":
                    try:
                        res = refresher(pr, git=git, gh=gh_c, now=now, dry_run=dry_run, any_route=True)
                    except Exception as e:  # noqa: BLE001 — a refresh failure leaves the PR stuck, as before
                        res = {"pr": pr.get("number"), "status": "failed", "why": f"{type(e).__name__}: {e}"}
                    r.refreshed.append(res)
                    if res.get("status") in ("refreshed", "would_refresh"):
                        r.warnings.append(f"refreshed stale conflicting tick PR #{pr.get('number')} against main")
                        continue
                still.append(pr)
            stuck = still
        if stuck:
            raise TickAbort(_stuck_message(stuck[0], stale_pr_hours))
        pending = pending_prs.load(gh_c, open_prs, now, slug=slug, open_limit=OPEN_PR_LIMIT)
        if pending is None:
            raise TickAbort("gh pr list --state closed failed (cannot see which firmware a Jr PR holds)")
        if not pending.complete:
            # Degraded, not aborted (2026-11-18: one firmware's identity gap in #1839 stopped every lane for
            # four ticks). What could act on an unverified hold is skipped below: every stage not declared
            # `firmware_free`, open-PR hydration and the decision carry. GitHub unreadable stays an abort.
            r.degraded = ("pending-PR inventory incomplete, firmware stages skipped: " + "; ".join(pending.gaps))
            r.warnings.append(f"degraded: {r.degraded}")
        protection = publish.protection_status(slug, gh=gh_c)
        if not protection.ok:
            if dry_run:
                r.warnings.append(f"branch protection: {protection.reason}")
            else:
                raise TickAbort(f"branch protection: {protection.reason}")

        # 2. worktree (real runs only); a dry run works on a throwaway copy of the clone's tree
        if dry_run:
            scratch = dry_run_tree.copy(REPO)
            baseline = dry_run_tree.fingerprint(scratch)
            root, ledger_path = scratch, scratch / "jr" / "proposed_ledger.json"
        else:
            wt = publish.add_worktree(git=git)
            if not publish.is_clean(wt, git=git):
                raise TickAbort("fresh worktree is not clean")
            root, ledger_path = wt.path, wt.path / "jr" / "proposed_ledger.json"
            r.base_sha = wt.base_sha[:7]

        # 3. memory
        #    A dry run runs the same reconciliation against its throwaway ledger copy and reports
        #    the records it changed as would-be writes; it never purges the site's cache.
        catalogued = {p.parent.name for p in (root / "data" / "firmware").glob("*/firmware.md")}
        ledger_before = memory.load(ledger_path)["by_id"] if dry_run else {}
        expired = memory.expire(path=ledger_path, now=now)
        state_fn = pr_state or (lambda ref: memory.gh_pr_close_info(ref, gh=gh_c))   # timeouts are never vetoes
        settled = memory.reconcile_prs(state_fn, path=ledger_path, now=now)
        # 3b. hydrate the working ledger from open Jr PRs BEFORE reconcile_merged, so the
        #     content stages can see firmware already sitting in an un-merged PR (this worktree
        #     started from origin/main, whose ledger lacks those entries) and do not re-author
        #     it — and so an accidental merged->proposed mislabel self-heals within the same
        #     tick (reconcile_merged flips any hydrated id that is already catalogued back to
        #     merged). Best-effort: a dedup step (incl. a spent budget) must never abort a tick;
        #     the stages enforce the budget. memory.record_proposed already refuses to downgrade
        #     a merged or permanently-rejected record.
        try:
            if not r.degraded:          # degraded: the open PRs' content is exactly what failed to verify
                r.hydrated = hydrate_open_pr_ledger(gh_c, now, ledger_path, repo_slug=slug, pending=pending,
                                                    open_prs=tick_prs)
        except Exception as e:  # noqa: BLE001
            r.warnings.append(f"open-PR ledger hydration failed: {type(e).__name__}: {e}")
        # 3b'. carry the TTL'd decisions open tick PRs committed (read in the preflight, before any
        #     close): a jr-review PR waiting for the owner, or a superseded bookkeeping PR, must not
        #     hold admit's progress off main — they ride this tick's PR. That includes a "no ESP target
        #     stated" decision (2026-12-11: its PR is AUTO, so 3c never reads it). Best-effort like hydration.
        try:
            r.carried = [] if r.degraded else [{"pr": ref, "id": fid}
                                               for ref, fid in memory.carry_decisions(open_pr_ledgers, path=ledger_path, now=now)]
        except Exception as e:  # noqa: BLE001
            r.warnings.append(f"open-PR decision carry failed: {type(e).__name__}: {e}")
        # 3c. owner-review decisions (SPEC-jr-review-routing.md §5): every target an open or closed
        #     jr-review PR raised becomes a live decision in this ledger BEFORE the stages, so the
        #     admit gate holds an unchanged one instead of asking again — and the decision rides this
        #     tick's bookkeeping (AUTO) PR onto main. Best-effort like the hydration above.
        try:
            reviewed = review_memory.reconcile(gh_c, ledger_path, now)
            if reviewed is None:
                r.warnings.append("jr-review decisions unreadable (gh pr list failed): an unchanged target may be asked again")
            else:
                r.review_decisions = reviewed
        except Exception as e:  # noqa: BLE001
            r.warnings.append(f"jr-review decisions failed: {type(e).__name__}: {e}")
        merged = memory.reconcile_merged(catalogued, path=ledger_path, now=now)
        # A PR that merged between our fetch of origin/main and the `gh pr view` above is
        # catalogued on GitHub but not yet in this worktree: treat what reconcile_prs just
        # settled as catalogued, or it would be rejected as "removed from catalog".
        removed = memory.reconcile_removed(catalogued | set(settled["merged"]), path=ledger_path, now=now)
        # 3d. every catalogued firmware's id belongs to its own source (2026-11-18): a namesake fork's
        #     decision under that id moves to its repo note, so no tick PR aborts on a borrowed identity.
        owned = memory.reconcile_catalogued(_catalog_sources(root / "data" / "firmware"), path=ledger_path, now=now,
                                            resolve_id=lambda r: _github_repo_id(gh_c, r))
        counts = {"expired": len(expired), "merged": len(settled["merged"]) + len(merged),
                  "rejected": len(settled["rejected"]), "removed": len(removed),
                  "catalogued": len(owned["added"]) + len(owned["moved"]) + len(owned["renamed"])}
        purge = bool(settled["merged"] or merged or removed)
        if dry_run:
            r.memory = {}
            r.dry_writes += _ledger_changes(ledger_before, ledger_path)
            baseline = dry_run_tree.fingerprint(scratch)     # from here on, nothing may change the copy
            r.warnings.append("memory: dry-run, reconciliation not written ("
                              + ", ".join(f"{k} {v}" for k, v in counts.items())
                              + (", would purge the catalog cache)" if purge else ")"))
        else:
            r.memory = counts
            if purge:
                r.revalidate = revalidate(env.get("REVALIDATE_SECRET"))

        # 4. gauge
        g = gauge(root / "data")
        r.boards_pct = float(g.get("entities", {}).get("boards", {}).get("pct", 0.0))
        r.overall_pct = float(g.get("overall_pct", 0.0))

        # 4b. data-quality trend snapshot (SPEC-data-trend.md) — non-dry-run only, best-effort like
        #     the hydrate step: a snapshot failure appends a warning and NEVER aborts the tick. The
        #     two written docs/telemetry paths join the commit pathspec via r.extra_paths; the
        #     row+delta ride on the report for the PR body's one data-delta line.
        if not dry_run:
            try:
                today = now.strftime("%Y-%m-%d")
                r.data_row, r.data_delta, snap_paths = snapshot(root, today)
                for p in snap_paths:
                    if p not in r.extra_paths:
                        r.extra_paths.append(p)
            except Exception as e:  # noqa: BLE001 — a report step must never abort the tick
                r.warnings.append(f"data snapshot failed: {type(e).__name__}: {e}")
        else:
            import data_snapshot  # noqa: E402  (jr/ is already on sys.path)
            today = now.strftime("%Y-%m-%d")
            r.dry_writes += [{"path": p, "field": f"row {today}" if p.endswith(".jsonl") else "*", "value": None}
                             for p in data_snapshot.snapshot_paths(today)]

        # 4c. the home's card order (jr/home_order.py, site-360 leftovers S2b): rewritten once a week, a bookkeeping path
        #     under docs/telemetry/ that rides this commit like the trend snapshot. Best-effort: never aborts the tick.
        #     Injected by main() only (it reads the runtime star counts over the network).
        if home_order is not None and not dry_run:
            try:
                written = home_order(root, now.strftime("%Y-%m-%d"))
                if written and written not in r.extra_paths:
                    r.extra_paths.append(written)
            except Exception as e:  # noqa: BLE001 — a report step must never abort the tick
                r.warnings.append(f"home order failed: {type(e).__name__}: {e}")

        # 4d. the recipes' first-seen dates (jr/recipes_seen.py, SPEC-monetization.md §7): every recipe on main the file
        #     lacks gets today's date, append-only; the weekly newsletter digest (a Vercel cron) reads it. A bookkeeping
        #     path under docs/telemetry/ that rides this commit like the home order. Best-effort: never aborts the tick.
        if recipes_seen is not None and not dry_run:
            try:
                written = recipes_seen(root, now.strftime("%Y-%m-%d"))
                if written and written not in r.extra_paths:
                    r.extra_paths.append(written)
            except Exception as e:  # noqa: BLE001 — a report step must never abort the tick
                r.warnings.append(f"recipes seen failed: {type(e).__name__}: {e}")

        # 5. allocation — hourly: the gauge-driven A/B split, TILTED by demand; manual (--track):
        #    the override text. The demand steer (SPEC-demand-steering.md) is best-effort like the
        #    snapshot/hydrate steps: any failure warns and leaves bias=0 (allocator behaves exactly
        #    as SPEC-data-completion.md defines), never aborts. A stale/missing snapshot → no steer.
        if hourly:
            bias = 0.0
            try:
                snap = demand(root, now.strftime("%Y-%m-%d"))
            except Exception as e:  # noqa: BLE001 — a report/steer step must never abort the tick
                snap = None
                r.warnings.append(f"demand load failed: {type(e).__name__}: {e}")
            if snap:
                r.demand_meta = {"stale": bool(snap.get("stale")), "age_days": snap.get("age_days"),
                                 "date": snap.get("date")}
                if not snap.get("stale"):
                    try:
                        sig = demand_signal.steer_signal(snap)
                        bias = float(sig.get("bias") or 0.0)
                        r.demand_signal = sig
                        r.alignment = demand_signal.alignment(snap, r.data_row)
                    except Exception as e:  # noqa: BLE001
                        bias = 0.0
                        r.warnings.append(f"demand steer failed: {type(e).__name__}: {e}")
            # 5a. yield (SPEC-data-completion.md "Yield"): the trailing ledger per lane; a lane dead over a
            #     full window keeps the floor, the producer gets the rest; both dead → stall, split unchanged.
            steer_cfg, steer_warnings = steering.load(root)
            r.warnings += steer_warnings
            ycfg = steer_cfg["yield"]
            carried_yield, yield_rows = [], []
            try:
                main_rows = yield_ledger.read_rows(root / yield_ledger.RELPATH)
                carried_yield = yield_ledger.rows_missing(main_rows, open_pr_yield)
                yield_rows = main_rows + carried_yield
                r.yields = yield_ledger.lane_yield(yield_rows, now, ycfg["window_ticks"])
            except Exception as e:  # noqa: BLE001 — a report/steer step must never abort the tick
                r.yields = None
                r.warnings.append(f"yield ledger unreadable: {type(e).__name__}: {e}")
            # 5a'. the lane yield wire (jr/lane_yield.py): COMPLETE vs GROW by their measured 14-day impressions, once
            #      both have a row in docs/telemetry/lane-yield.jsonl; until then the gauge band stands. Never aborts.
            lane_latest, yield_share = {}, None
            try:
                lane_latest = lane_yield.latest(lane_yield.read_rows(root / lane_yield.RELPATH))
                yield_share = lane_yield.backfill_share(lane_latest)
            except Exception as e:  # noqa: BLE001
                r.warnings.append(f"lane yield unreadable: {type(e).__name__}: {e}")
            split = allocator.allocate(r.boards_pct, steer_cfg["hourly_units"], bias=bias, yields=r.yields,
                                       window_ticks=ycfg["window_ticks"], floor_units=ycfg["floor_units"],
                                       yield_share=yield_share)
            steer = f" · demand bias {bias:+g}" if bias else ""
            ytxt = ""
            if r.yields and r.yields.get("ticks_in_window"):      # no rows yet: nothing to steer by, nothing claimed
                dead = yield_ledger.dead_lanes(r.yields, ycfg["window_ticks"])
                ytxt = " · " + yield_ledger.summary(r.yields) + (f" → {', '.join(dead)} at floor" if dead else "")
                r.stall = yield_ledger.stall(yield_rows, now, ycfg)      # each lane over its own stall window
                if r.stall:
                    r.warnings.append(yield_ledger.stall_warning(r.stall))
            lane_txt = lane_yield.report(lane_latest, yield_share)
            r.allocation = (f"boards {r.boards_pct:.1f}% -> "
                            f"backfill {split['backfill']} / firmware {split['firmware']} (hourly){steer}{ytxt}"
                            + (f" · {lane_txt}" if lane_txt else ""))
            r.split = dict(split)
            stages = list(stages) + hourly_stages(split)
        else:
            n = len(stages)
            r.allocation = (f"boards {r.boards_pct:.1f}% -> A0/B{n} (manual track)" if n
                            else f"boards {r.boards_pct:.1f}% -> A0/B0 (no content stages registered)")

        # 5b. the jr-review cap: at the cap, no stage that can open another review PR runs. A stage
        #     opts out only by declaring `produces_review = False`; unsure -> it produces review.
        if len(r.review_prs) >= review_cap:
            keep = [s for s in stages if getattr(s, "produces_review", True) is False]
            r.review_capped = (f"jr-review cap reached ({len(r.review_prs)}/{review_cap} open): "
                               f"skipped {len(stages) - len(keep)} review-producing stage(s)")
            r.warnings.append(r.review_capped)
            stages = keep

        # 5c. degraded (pending-PR inventory incomplete): only stages declared `firmware_free` run; unsure ->
        #     the stage could act on an unverified hold and is skipped.
        if r.degraded:
            keep = [s for s in stages if getattr(s, "firmware_free", False) is True]
            r.warnings.append(f"degraded: skipped {len(stages) - len(keep)} firmware stage(s)")
            stages = keep

        # 6. stages
        ctx = TickContext(root=root, ledger_path=ledger_path, now=now, gh=gh_c, git=git,
                          budget=budget, dry_run=dry_run, env=env, pending=pending)
        for stage in stages:
            res = stage(ctx)
            r.stages.append({"name": res.name, "paths": list(res.paths), "summary": res.summary,
                             "needs_human": res.needs_human, "items": list(res.items), "review": list(res.review),
                             "would_write": list(res.would_write) if dry_run else [],
                             "produced": int(res.produced or res.admitted or 0), "counts": dict(res.counts)})
            r.admitted += res.admitted
            for k, v in res.rejects.items():
                r.rejects[k] = r.rejects.get(k, 0) + v
            if admit_watcher is not None and res.name == "admit" and res.backlog is not None:
                try:      # the stall alarm (jr/admit_progress.py) never aborts the tick
                    token = _ADMIT_DECIDED.set((res.counts or {}).get("newly_decided"))
                    try:
                        r.admit_progress = admit_watcher(res.backlog, res.summary, now, dry_run) or {}
                    finally:
                        _ADMIT_DECIDED.reset(token)
                except Exception as e:  # noqa: BLE001
                    r.warnings.append(f"admit progress unavailable: {type(e).__name__}: {e}")

        # 6a. the hardware lab's queue (jr/lab/feeder.py, 2026-11-30): once a UTC day, deterministic rules, no model;
        #     docs/lab/queue.json is tick bookkeeping (review_routing.BOOKKEEPING_FILES) riding this commit. A feeder
        #     failure warns and never aborts.
        if hourly and lab_queue is not None:
            try:
                if lab_queue(root, now, dry_run):
                    from lab import feeder as lab_feeder
                    if dry_run:
                        r.dry_writes.append({"path": lab_feeder.RELPATH, "field": "lab queue", "value": None})
                    elif lab_feeder.RELPATH not in r.extra_paths:
                        r.extra_paths.append(lab_feeder.RELPATH)
            except Exception as e:  # noqa: BLE001
                r.warnings.append(f"lab queue failed: {type(e).__name__}: {e}"[:200])

        # 6b. yield ledger (SPEC-data-completion.md "Yield"): one row per content stage this tick, an AUTO
        #     bookkeeping path (docs/telemetry/) that rides the tick's commit like the trend snapshot. A ledger
        #     failure warns and never aborts; the dry run lists the would-be rows.
        tick_rows: list[dict] = []          # this tick's own yield rows: the stall watch (6c) judges with them
        if hourly and r.split is not None:
            try:
                rows = yield_ledger.rows_for_tick(r.stages, r.split, now, calls=budget.calls,
                                                  seconds=budget.elapsed(), units_topics=TOPICS_PER_TICK)
                tick_rows = list(rows)
                rows += yield_ledger.rows_missing(rows, carried_yield)     # the open PRs' rows ride this commit
                if rows and not dry_run:
                    yield_ledger.append_rows(root / yield_ledger.RELPATH, rows)
                    if yield_ledger.RELPATH not in r.extra_paths:
                        r.extra_paths.append(yield_ledger.RELPATH)
                elif rows:
                    r.dry_writes.append({"path": yield_ledger.RELPATH, "field": f"{len(rows)} row(s) {yield_ledger.tick_stamp(now)}",
                                         "value": None})
            except Exception as e:  # noqa: BLE001
                r.warnings.append(f"yield ledger write failed: {type(e).__name__}: {e}")
            # 6b'. the lane yield ledger (jr/lane_yield.py): this ISO week's rows from the outcome loop's newest cohort
            #      file in the runner's state dir, once a week; it rides the tick's commit like the ledger above.
            try:
                lane_rows = lane_yield.pending_rows(root / lane_yield.RELPATH, lane_yield.state_dir(), now.date())
                if lane_rows and not dry_run:
                    lane_yield.append_week(root / lane_yield.RELPATH, lane_rows)
                    if lane_yield.RELPATH not in r.extra_paths:
                        r.extra_paths.append(lane_yield.RELPATH)
                elif lane_rows:
                    r.dry_writes.append({"path": lane_yield.RELPATH, "field": f"{len(lane_rows)} lane row(s) {lane_rows[0]['week']}",
                                         "value": None})
            except Exception as e:  # noqa: BLE001
                r.warnings.append(f"lane yield write failed: {type(e).__name__}: {e}")
            # 6b''. GUARD's daily snapshots (jr/judge_store.py): each day's file from the runner's state dir that is not in
            #       docs/telemetry/judge/ yet rides the tick's commit, so git is the judge's time series.
            try:
                for src, dest in judge_store.pending_snapshots(root / judge_store.RELDIR, judge_store.state_dir()):
                    rel = f"{judge_store.RELDIR}/{dest.name}"
                    if dry_run:
                        r.dry_writes.append({"path": rel, "field": "GUARD snapshot", "value": None})
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(src.read_text())
                    if rel not in r.extra_paths:
                        r.extra_paths.append(rel)
            except Exception as e:  # noqa: BLE001
                r.warnings.append(f"GUARD snapshot copy failed: {type(e).__name__}: {e}")
            # 6d. the audit block's demand-work counts (SPEC-espatlas-jr.md §3d rule 5): receipts by class/state
            try:
                r.work_audit = work_audit(root / "docs" / "demand" / "work-receipts.json")
            except Exception as e:  # noqa: BLE001
                r.warnings.append(f"work audit unavailable: {type(e).__name__}: {e}")
            # 6c. stall watch (SPEC-jr-self-heal.md §1b): a lane silent over the stall window is an incident
            #     for the heal delegate, with this tick's stage summaries as evidence; a lane producing again
            #     resolves its incident. Never aborts the tick.
            #     The window ends with THIS tick: a lane its own rows show producing has not stalled (§1b, 2026-12-11).
            if stall_watcher is not None and (r.stall or (r.yields and r.yields.get("ticks_in_window"))):
                try:
                    stall_now, yields_now, recovered = yield_ledger.after_tick(r.stall, r.yields, tick_rows)
                    if recovered:
                        r.stall = stall_now
                        r.warnings = [w for w in r.warnings if not w.startswith("stall: ")]
                        if r.stall:
                            r.warnings.append(yield_ledger.stall_warning(r.stall))
                    r.stall_watch = stall_watcher(r.stall, yields_now, r.stages, r.rejects, now, dry_run) or {}
                except Exception as e:  # noqa: BLE001
                    r.stall_watch = {"status": "unavailable", "why": f"{type(e).__name__}: {e}"}
                _note_stall_watch(r)

        # 6e. backfills are their own PR, owned by jr-data-merge (root-cause plan step 3, 2026-11-26): the board
        #     files the backfill stage wrote leave the tick PR (which routed them to jr-review, where nothing
        #     ever merged them) and go out through `backfill_publisher`; a dry run publishes nothing.
        bf = [p for st in r.stages if st.get("name") == "backfill" for p in st.get("paths", []) if _BOARD_MD.match(p)]
        if bf and backfill_publisher is not None:
            for st in r.stages:
                if st.get("name") == "backfill":
                    st["paths"] = [p for p in st.get("paths", []) if p not in bf]
            if not dry_run:
                # the guard first (review BLOCK of #2125): a red guard publishes nothing, the backfill PR included
                r.guard = guard(root)
                if not r.guard.get("ok"):
                    out = (r.guard.get("output") or "").strip()
                    print("jr-tick guard output:\n" + out, file=sys.stderr)
                    first = next((l.strip() for l in out.splitlines() if "✗" in l or "rror" in l or "FAIL" in l), "")
                    raise TickAbort("guard red — worktree discarded, nothing published" + (f" · {first[:160]}" if first else ""))
                try:
                    res_bf = backfill_publisher(root, bf, now=now, git=git, gh=gh, slug=slug, protection=protection) or {}
                    r.warnings.append(f"backfill PR: {res_bf.get('pr_url') or res_bf.get('reason') or res_bf.get('skipped') or 'none'}")
                except Exception as e:  # noqa: BLE001 — a backfill publish failure never aborts the tick
                    r.warnings.append(f"backfill publish failed: {type(e).__name__}: {e}")

        # 7. guard once (data writes only), 8. publish — when a stage wrote OR memory changed;
        #    a ledger-only tick still ships, or every reconciliation would die with the worktree.
        ledger_changed = (bool(r.review_decisions) or bool(r.carried)
                          or (any(r.memory.values()) if r.memory else False))
        if (r.paths or ledger_changed) and not dry_run:
            if r.paths:
                r.guard = guard(root)
                if not r.guard.get("ok"):
                    out = (r.guard.get("output") or "").strip()
                    print("jr-tick guard output:\n" + out, file=sys.stderr)          # the wrapper's log keeps the whole thing
                    first = next((l.strip() for l in out.splitlines() if "✗" in l or "rror" in l or "FAIL" in l), "")
                    raise TickAbort("guard red — worktree discarded, nothing published"
                                    + (f" · {first[:160]}" if first else ""))
                subject = f"feat(jr): tick {now.strftime('%Y-%m-%d %H:%M')} UTC — {len(r.paths)} path(s)"
            else:
                subject = f"chore(jr): tick {now.strftime('%Y-%m-%d %H:%M')} UTC — memory reconciliation"
            # publish gets the UNCOUNTED gh: its two calls (pr create, pr merge) must never be cut
            # off by the budget after the push has already happened.
            r.budget = budget.summary()          # the body must carry the real spend, not an empty field
            res = publish.publish(wt, r.paths, subject, report.render_pr_body(r), git=git, gh=gh,
                                  now=now, repo_slug=slug, needs_human=r.needs_human,
                                  protection=protection, auto_merge=auto_merge, stages=r.stages)
            r.publish = res.as_dict()
    except BudgetExceeded as e:
        r.aborted = f"budget: {e}"
    except TickAbort as e:
        r.aborted = str(e)
    except Exception as e:  # noqa: BLE001 — a tick must always end with a report line
        r.aborted = f"{type(e).__name__}: {e}"
    finally:
        if wt is not None:
            try:
                publish.remove_worktree(wt, git=git)
                if r.publish and r.publish.get("branch"):
                    publish.cleanup_branch(r.publish["branch"], git=git)
            except Exception as e:  # noqa: BLE001 — cleanup must never eat the report
                r.warnings.append(f"worktree cleanup failed: {type(e).__name__}: {e}")
        if scratch is not None:
            try:
                _dry_run_strays(r, baseline, scratch)   # also after an abort: what got written is still owed
            except Exception as e:  # noqa: BLE001 — the report line must always print
                r.warnings.append(f"dry-run stray check failed: {type(e).__name__}: {e}")
            dry_run_tree.remove(scratch)
        if lock is not None:
            _release_tick_lock(lock)
        r.budget = budget.summary()

    # 8b. abort watch (SPEC-jr-self-heal.md §1c): the same abort twice in a row is an incident for the heal
    #     delegate; a completed tick resolves it. Never changes the tick's outcome.
    if abort_watcher is not None:
        try:
            r.abort_watch = abort_watcher(r.aborted or r.degraded or None, now, dry_run) or {}
        except Exception as e:  # noqa: BLE001
            r.abort_watch = {"status": "unavailable", "why": f"{type(e).__name__}: {e}"}
        _note_abort_watch(r)

    # 9. keep Jr's own review PRs mergeable (jr/review_refresh.py, SPEC-jr-review-routing.md §8): after the
    #    tick's own worktree is gone, refresh at most REFRESH_MAX of its CONFLICTING jr-review PRs. Each
    #    refresh decides its own limits and skips with a reason; a failure warns, never aborts the tick.
    if refresher is not None and not r.aborted:
        due = [pr for pr in tick_prs if review_routing.has_review_label(pr) and pr.get("mergeable") == "CONFLICTING"]
        for pr in due[:REFRESH_MAX]:
            try:
                r.refreshed.append(refresher(pr, git=git, gh=gh_c, now=now, dry_run=dry_run))
            except Exception as e:  # noqa: BLE001
                r.warnings.append(f"review PR refresh #{pr.get('number')} failed: {type(e).__name__}: {e}")
    # 10. chores (jr/chores.py, SPEC-jr-self-heal.md §1d): what a person did on open PRs — a conflict or an
    #     agent BLOCK becomes a PR-fix incident, cleared ones resolve, a daily digest names what still needs
    #     a human. Runs after an abort too (the PRs need it most then); never changes the tick's outcome.
    if chores_runner is not None:
        try:
            r.chores = chores_runner(gh_c, now, dry_run) or {}
        except Exception as e:  # noqa: BLE001
            r.chores = {"status": "unavailable", "why": f"{type(e).__name__}: {e}"}
        if r.chores.get("status") != "ok":
            r.warnings.append(f"chores unavailable: {r.chores.get('why')}")
        for i in r.chores.get("recorded") or []:
            r.warnings.append(f"chore incident {i} recorded")
        for w in r.chores.get("warnings") or []:
            r.warnings.append(str(w))
    line = report.render_line(r)
    print(line)
    review_opened = (r.publish or {}).get("route") == review_routing.REVIEW
    if telegram and not dry_run and notifier is not None and (r.aborted or r.degraded or r.needs_human or review_opened):
        try:
            notifier(line)
        except Exception:  # noqa: BLE001 — Telegram down must not fail the tick
            pass
    if telegram and not dry_run and notifier is not None:
        for nudge in ((r.ci_watch or {}).get("nudges") or []) + ((r.stall_watch or {}).get("nudges") or []) \
                + ((r.admit_progress or {}).get("nudges") or []) + ((r.abort_watch or {}).get("nudges") or []) \
                + ((r.chores or {}).get("nudges") or []) + ([r.chores["digest"]] if (r.chores or {}).get("digest") else []):
            try:
                notifier(nudge)
            except Exception:  # noqa: BLE001 — Telegram down must not fail the tick
                pass
    return r


def _on_sigterm(signum, frame):
    # scripts/jr-tick.sh wraps the tick in `timeout`, which sends SIGTERM. Python's default
    # disposition dies WITHOUT running `finally`, leaking the worktree and skipping the report.
    # Raising turns it into an ordinary abort: worktree removed, one line printed, exit 1.
    raise TickAbort("terminated by SIGTERM (timeout)")


def stages_for(track: str | None, budget_units: int, only: list[str] | None = None) -> list | None:
    """The stage list for a CLI run. None → the registered STAGES (empty until the Phase 6
    cutover). Track B (PLAN §4 Phase 4, driven by hand until the cutover:
    `--track B --budget 3`) maps the most under-mapped firmware's boards as cited recipes.
    Track A (Phase 3, driven by hand until the cutover: `--track A --budget N`) admits new
    firmware from the launcher catalog as cited records."""
    if track is None:
        return None
    if track.upper() == "B":
        import stage_boardmap
        return [lambda ctx: stage_boardmap.run(ctx, budget=budget_units, only=only)]
    if track.upper() == "A":
        import stage_admit
        return [lambda ctx: stage_admit.run(ctx, budget=budget_units)]
    raise SystemExit(f"unknown track {track!r} (tracks A and B)")


def main(argv=None) -> int:
    signal.signal(signal.SIGTERM, _on_sigterm)
    ap = argparse.ArgumentParser(description="EspAtlas Jr hourly tick")
    ap.add_argument("--dry-run", action="store_true",
                    help="read-only: stages run on a throwaway copy, would-be writes listed; no PR, no Telegram")
    ap.add_argument("--no-telegram", action="store_true")
    ap.add_argument("--max-calls", type=int, default=Budget().max_calls)
    ap.add_argument("--max-seconds", type=float, default=Budget().max_seconds)
    ap.add_argument("--track", choices=["A", "B", "a", "b"], default=None, help="run ONE content track by hand (B = map boards as recipes)")
    ap.add_argument("--budget", type=int, default=3, help="units for --track (B: firmware per run)")
    ap.add_argument("--firmware", default=None,
                    help="--track B only: comma-separated firmware ids to map, in this order, ignoring freshness (manual override of the selector)")
    ap.add_argument("--no-auto-merge", action="store_true",
                    help="open the PR but never request auto-merge (a human merges) — the manual-track default until the cutover")
    args = ap.parse_args(argv)
    only = [f.strip() for f in args.firmware.split(",") if f.strip()] if args.firmware else None
    if only and (args.track or "").upper() != "B":
        ap.error("--firmware needs --track B")
    r = run_tick(dry_run=args.dry_run, telegram=not args.no_telegram,
                 budget=Budget(max_calls=args.max_calls, max_seconds=args.max_seconds),
                 stages=stages_for(args.track, args.budget, only), auto_merge=not args.no_auto_merge,
                 lock_path=Path(os.environ["JR_TICK_LOCK"]) if os.environ.get("JR_TICK_LOCK") else None,
                 ci_watcher=default_ci_watcher, stall_watcher=default_stall_watcher, admit_watcher=default_admit_watcher,
                 abort_watcher=default_abort_watcher, refresher=review_refresh.refresh,
                 backfill_publisher=default_backfill_publisher,
                 chores_runner=default_chores_runner, home_order=default_home_order, lab_queue=default_lab_queue,
                 recipes_seen=default_recipes_seen)
    return 1 if r.aborted else 0


if __name__ == "__main__":
    sys.exit(main())
