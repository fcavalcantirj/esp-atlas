#!/usr/bin/env python3
"""The one serialized merger of Jr's data PRs (scripts/data_merge.py; Jr redesign plan, step 6).

Jr's tick publishes build-target facts in PRs labelled `jr-data`. This coordinator is the ONLY thing that merges
them. A `jr-quarantine` PR (a failing fact hidden) has NO machine path (jr/kinds.py, slice 2, 2026-11-29): this
coordinator, the agent reviewer and the code canary all leave it to a person. The coordinator is LEVEL-TRIGGERED: every run reads
the open PRs and main as they are now and decides each PR afresh, so a run that GitHub replaced or cancelled
loses nothing. It runs in the `jr-data-merge` workflow (one concurrency group) from main's own code.

For each open PR, decide() answers one of:
  merge          eligible, both switches on, every required check green at the head, the head contains main's
                 tip, the diff inside its scope, the bookkeeping only adds or updates entries, within the limits;
                 the merge is `gh pr merge --merge --match-head-commit <head>`;
  update-branch  the head is behind main (strict up-to-date: checks must run on a head that contains main);
  wait           a required check is still running;
  close-timeout  open more than STALE_HOURS and not mergeable: closed with the `jr-timeout` label and a
                 marker comment, which jr/pending_prs.py treats as a re-queue, not a 30-day veto;
  skip           with the reason (not eligible, a switch off, a failed or missing check, out of scope, ...).

Scope of a `jr-data` PR: added build-target recipes, added firmware records with their signals, and the
enumerated bookkeeping files; never a modified or deleted record. A BACKFILL PR (`jr/tick-*-bf`, root-cause plan,
2026-11-26) has its own switch (`backfill_automerge`) and scope: modified board.md files only, every one of which
this run re-derives itself through scripts/check_claims.check_board_backfill from main's code (zero re-derived
fields is never a merge), counted in FIELDS per PR and per UTC day. Scope of a `jr-quarantine` PR: only
data/quarantine.json, never subject to the fact limits. `--dry-run` (the default) only prints.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "jr"))
# Jr autonomy slice 4 (2026-11-30): in CI this file runs from the `jr-trusted` tag; the switches and the catalog it
# judges against are main's, read from --state-root (main's checkout). Without it: this checkout (local runs, tests).
STATE = REPO

import demand_canary  # noqa: E402
import kinds  # noqa: E402  (jr/kinds.py: the kinds, their owner labels, switches and timeouts; human-only)

JR_LOGIN = "espatlas-jr"
DATA_LABEL, QUARANTINE_LABEL, TIMEOUT_LABEL = kinds.DATA_LABEL, kinds.QUARANTINE_LABEL, kinds.TIMEOUT_LABEL
TIMEOUT_MARKER = kinds.TIMEOUT_MARKER
REQUIRED_CHECKS = ("schema", "tests", "jr-tests", "quotes", "claims")
MAX_FACTS_PER_PR, MAX_FACTS_PER_DAY = 10, 30
MAX_FIELDS_PER_PR, MAX_FIELDS_PER_DAY = 12, 40
_BOARD = re.compile(r"^data/boards/[^/]+/[^/]+/board\.md$")
STALE_HOURS = kinds.KINDS["bf"].timeout_hours
HELD_HOURS = 6     # a held-back AUTO tick/demand PR (auto-merge never armed) is re-queued after this (slice 2 PR C)
_RECIPE = re.compile(r"^data/recipes/([^/]+)/recipe\.md$")
_FIRMWARE = re.compile(r"^data/firmware/([^/]+)/firmware\.md$")
_SIGNALS = re.compile(r"^data/firmware/([^/]+)/signals\.json$")
_LAB_FILE = re.compile(r"^docs/lab/.+$")
_TELEMETRY_DAY = re.compile(r"^docs/telemetry/data-\d{4}-\d{2}-\d{2}\.md$")
BOOKKEEPING = {"jr/proposed_ledger.json": ("by_id", "by_repo"), "jr/board_cooldown.json": ("by_board",)}
APPEND_ONLY = ("docs/telemetry/yield.jsonl", "docs/telemetry/data-trend.jsonl")


def keys_kept(base: dict, head: dict, groups: tuple) -> bool:
    """Every entry under `groups` in main's file is still in the PR's (entries may be added or updated, never
    removed): the ledger's statuses and the cooldown's expiries change legitimately."""
    return all(set((base or {}).get(g) or {}) <= set((head or {}).get(g) or {}) for g in groups)


def lines_appended(base: str, head: str) -> bool:
    return head.startswith(base)


def _hours(since: str, now: str) -> float:
    a = datetime.fromisoformat(since.replace("Z", "+00:00"))
    b = datetime.fromisoformat(now.replace("Z", "+00:00"))
    return (b - a).total_seconds() / 3600


def _lab_scope(files: list[dict]) -> tuple[list[str], int]:
    """A jr/lab-* PR (the hardware lab, 2026-11-30): MODIFIED recipe.md files (their fields re-checked by
    scripts/check_lab.check_recipe) and files under docs/lab/ (logs, results, the queue). Nothing else."""
    problems, recipes = [], 0
    for f in files:
        p, st = f["path"], f["status"]
        if _RECIPE.match(p):
            if st != "modified":
                problems.append(f"scope: a lab PR only modifies existing recipes ({st} {p})")
            else:
                recipes += 1
        elif not _LAB_FILE.match(p):
            problems.append(f"scope: {st} {p}")
    return problems, recipes


def _scope(kind: str, files: list[dict]) -> tuple[list[str], int]:
    """(problems, number of facts added) for the PR's full file list."""
    problems, facts = [], 0
    if kind == QUARANTINE_LABEL:
        for f in files:
            if f["path"] != "data/quarantine.json" or f["status"] != "modified":
                problems.append(f"scope: {f['status']} {f['path']} in a quarantine PR")
        return problems, 0
    new_firmware = {m.group(1) for f in files if f["status"] == "added" and (m := _FIRMWARE.match(f["path"]))}
    for f in files:
        p, st = f["path"], f["status"]
        if _RECIPE.match(p) or _FIRMWARE.match(p):
            if st != "added":
                problems.append(f"existing record {st}: {p}")
            elif _RECIPE.match(p):
                facts += 1
        elif (m := _SIGNALS.match(p)):
            if st != "added" or m.group(1) not in new_firmware:
                problems.append(f"signals for a firmware this PR does not add: {st} {p}")
        elif p in BOOKKEEPING or p in APPEND_ONLY:
            if st != "modified":
                problems.append(f"scope: bookkeeping {st}: {p}")
        elif _TELEMETRY_DAY.match(p):
            if st != "added":
                problems.append(f"scope: {st} {p}")
        else:
            problems.append(f"scope: {st} {p}")
    return problems, facts


def decide(pr: dict, st: dict, *, switches: dict, now: str) -> dict:
    """`pr`: one `gh pr list` entry. `st`: {"checks": {name: pass|pending|fail}, "behind_by": int, "files":
    [{path, status}], "bookkeeping_ok": bool, "facts_today": int}. `switches`: {"autonomy": {...}, "env": {...}}."""
    n, head = pr.get("number"), pr.get("headRefOid")
    out = lambda action, why="": {"pr": n, "head": head, "action": action, "why": why}  # noqa: E731
    labels = {l.get("name") for l in pr.get("labels") or []}
    kind = DATA_LABEL if DATA_LABEL in labels else QUARANTINE_LABEL if QUARANTINE_LABEL in labels else None
    branch = str(pr.get("headRefName") or "")
    if kind is None:
        return out("skip", "no jr-data / jr-quarantine label")
    if (pr.get("author") or {}).get("login") != JR_LOGIN:
        return out("skip", f"author is not {JR_LOGIN}")
    if pr.get("isCrossRepository"):
        return out("skip", "a fork's PR is never merged")
    if pr.get("baseRefName") != "main":
        return out("skip", "base is not main")
    lab = kind == DATA_LABEL and kinds.kind_of(branch) == "lab"
    prefix = kinds.LAB_PREFIX if lab else kinds.TICK_PREFIX if kind == DATA_LABEL else kinds.QUARANTINE_PREFIX
    if not branch.startswith(prefix):
        return out("skip", f"branch {branch} does not match the {kind} label")
    branch_kind = kinds.kind_of(branch)
    if branch_kind and not kinds.KINDS[branch_kind].machine_path:
        return out("skip", f"no machine path: a person merges {branch_kind} PRs (jr/kinds.py)")
    backfill = kind == DATA_LABEL and kinds.kind_of(branch) == "bf"
    # Slice 1 keeps today's rule: every other jr-data PR is judged as a build-target (bt) PR.
    switch_kind = "bf" if backfill else "lab" if lab else "bt" if kind == DATA_LABEL else "quarantine"
    on, why = kinds.switch_on(switch_kind, switches.get("autonomy"), switches.get("env"))
    if not on:
        return out("skip", why)
    checks = st.get("checks") or {}
    stale = _hours(pr.get("createdAt") or now, now) > STALE_HOURS
    owned = switch_kind in ("bf", "bt", "lab")   # jr-data-merge is the one owner of -bf, -bt and lab PRs

    def gate(why: str) -> dict:
        """A gate this PR fails. An owned PR past its kind's timeout that still cannot merge is closed as a timeout
        (a re-queue, never a veto): a skipped -bf blocked every later backfill (jr/tick.py, one open at a time)."""
        hours = kinds.KINDS[switch_kind].timeout_hours
        if owned and hours is not None and _hours(pr.get("createdAt") or now, now) > hours:
            return out("close-timeout", f"open over {hours} h and still not mergeable: {why}")
        return out("skip", why)
    failed = [c for c in REQUIRED_CHECKS if checks.get(c) not in ("pass", "pending")]
    if failed:
        if stale:
            return out("close-timeout", f"open over {STALE_HOURS} h with {', '.join(failed)} not passing")
        return out("skip", f"required check not passing: {', '.join(failed)}")
    if any(checks.get(c) == "pending" for c in REQUIRED_CHECKS):
        return out("wait", "required checks still running")
    # behind main: GitHub's branch protection decides (2026-11-26). With strict off it merges a behind PR whose
    # required checks passed; with strict on it refuses "not up to date", and act() then updates the branch. A
    # coordinator-made update by the Actions token triggers no CI, so updating first would strand the PR.
    if backfill:
        files = st.get("files") or []
        bad = [f"{f['status']} {f['path']}" for f in files if not (_BOARD.match(f["path"]) and f["status"] == "modified")]
        if bad or not files:
            return gate(f"scope: a backfill PR changes only existing board.md files ({', '.join(bad)[:200]})")
        bf = st.get("backfill") or {}
        if not bf.get("boards") or not bf.get("fields"):
            return gate("nothing re-derived: zero backfilled fields is never a merge")
        if bf.get("pass") != bf.get("boards") or bf.get("boards") != len(files):
            return gate("re-derivation did not pass every board: " + "; ".join(bf.get("problems") or [])[:240])
        if bf["fields"] > MAX_FIELDS_PER_PR:
            return gate(f"{bf['fields']} fields, more than {MAX_FIELDS_PER_PR} per PR")
        if st.get("fields_today", 0) + bf["fields"] > MAX_FIELDS_PER_DAY:
            return out("skip", f"would pass {MAX_FIELDS_PER_DAY} fields per day")      # a daily cap: never a timeout
        return out("merge")
    if lab:
        problems, recipes = _lab_scope(st.get("files") or [])
        if problems:
            return gate("; ".join(problems)[:300])
        lr = st.get("lab") or {}
        if not recipes or not lr.get("recipes"):
            return gate("no recipe re-checked by check_lab: zero is never a merge")
        if lr.get("recipes") != recipes:
            return gate(f"check_lab saw {lr.get('recipes')} recipes, the PR changes {recipes}")
        if lr.get("inconclusive"):
            # a fetch failed or the image parser is missing: a lab, network or setup failure is never a verdict. Wait; past the kind's timeout the PR is
            # closed as jr-timeout (a re-queue, never a veto)
            hours = kinds.KINDS["lab"].timeout_hours
            if _hours(pr.get("createdAt") or now, now) > hours:
                return out("close-timeout", "check_lab stayed INCONCLUSIVE past the timeout: " + "; ".join(lr.get("problems") or [])[:200])
            return out("wait", "check_lab INCONCLUSIVE: " + "; ".join(lr.get("problems") or [])[:200])
        if lr.get("pass") != recipes:
            return gate("check_lab does not pass every recipe: " + "; ".join(lr.get("problems") or [])[:240])
        if recipes > MAX_FACTS_PER_PR:
            return gate(f"{recipes} recipes, more than {MAX_FACTS_PER_PR} per PR")
        if st.get("lab_today", 0) + recipes > MAX_FACTS_PER_DAY:
            return out("skip", f"would pass {MAX_FACTS_PER_DAY} lab facts per day")   # a daily cap: never a timeout
        return out("merge")
    problems, facts = _scope(kind, st.get("files") or [])
    if problems:
        return gate("; ".join(problems)[:300])
    if kind == DATA_LABEL:
        if not st.get("bookkeeping_ok", False):
            return gate("bookkeeping removes entries or rewrites appended lines")
        if facts > MAX_FACTS_PER_PR:
            return gate(f"{facts} facts, more than {MAX_FACTS_PER_PR} per PR")
        if st.get("facts_today", 0) + facts > MAX_FACTS_PER_DAY:
            return out("skip", f"would pass {MAX_FACTS_PER_DAY} facts per day")       # a daily cap: never a timeout
        # 2026-11-28: the coordinator re-checks every added fact with MAIN's checker, as it already re-derives
        # backfills. A `claims` pass computed before a checker change is not trusted: #2100 passed before the
        # product-name refusal (#2140) and merged after it, putting the refused class on main.
        rc = st.get("recheck")
        if not rc or not rc.get("facts"):
            return gate("no fact re-checked by main's checker: zero is never a merge")
        if rc.get("pass") != rc.get("facts") or rc.get("facts") != facts:
            return gate("main's checker does not pass every fact: " + "; ".join(rc.get("problems") or [])[:240])
    return out("merge")


def decide_held(pr: dict, *, now: str) -> dict:
    """An AUTO tick or demand PR whose auto-merge jr/publish.py never armed (a switch off, trust not earned, no
    protection, deletions): nothing else merges it, and a stale one used to halt every tick for a person. This
    coordinator owns it (Jr full-autonomy slice 2 PR C, 2026-11-29): after HELD_HOURS it is closed as a plain timeout
    (a re-queue, never a veto); it is never merged here. Anything else is `skip`."""
    n, head = pr.get("number"), pr.get("headRefOid")
    out = lambda action, why="": {"pr": n, "head": head, "action": action, "why": why}  # noqa: E731
    branch = str(pr.get("headRefName") or "")
    kind = kinds.kind_of(branch)
    labels = {l.get("name") for l in pr.get("labels") or []}
    if kind not in ("tick", "demand"):
        return out("skip", f"not an AUTO tick/demand branch: {branch}")
    if (pr.get("author") or {}).get("login") != JR_LOGIN or pr.get("isCrossRepository") or pr.get("baseRefName") != "main":
        return out("skip", "not Jr's own PR on main")
    if pr.get("isDraft"):
        return out("skip", "a draft")
    if labels & {kinds.REVIEW_LABEL, DATA_LABEL, QUARANTINE_LABEL}:
        return out("skip", "routed to another owner")
    if pr.get("autoMergeRequest"):
        return out("skip", "auto-merge armed: GitHub merges it when its checks pass")
    if _hours(pr.get("createdAt") or now, now) <= HELD_HOURS:
        return out("skip", f"held back, younger than {HELD_HOURS} h")
    return out("close-timeout", f"held back over {HELD_HOURS} h: its auto-merge was never armed")


# --- live state (the workflow) -----------------------------------------------------------------------------

def _gh_json(gh, *args):
    return json.loads(gh(*args) or "null")


def gather(gh, slug: str, pr: dict, repo: Path = REPO) -> dict:
    n, head = pr["number"], pr["headRefOid"]
    checks = {c.get("name"): c.get("bucket") for c in _gh_json(gh, "pr", "checks", str(n), "--repo", slug, "--json", "name,bucket") or []}
    cmp = _gh_json(gh, "api", f"repos/{slug}/compare/main...{head}") or {}
    files = [{"path": f.get("filename"), "status": f.get("status")} for f in cmp.get("files") or []]

    def show(ref, path):
        p = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=repo, capture_output=True, text=True)
        return p.stdout if p.returncode == 0 else None

    ok = True
    subprocess.run(["git", "fetch", "-q", "origin", f"+{head}:refs/remotes/pr/{n}"], cwd=repo, capture_output=True)
    for path, groups in BOOKKEEPING.items():
        if any(f["path"] == path for f in files):
            b, h = show("origin/main", path), show(f"pr/{n}", path)
            ok = ok and b is not None and h is not None and keys_kept(json.loads(b), json.loads(h), groups)
    for path in APPEND_ONLY:
        if any(f["path"] == path for f in files):
            b, h = show("origin/main", path), show(f"pr/{n}", path)
            ok = ok and b is not None and h is not None and lines_appended(b, h)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    added = subprocess.run(["git", "log", "--since", f"{today}T00:00:00Z", "--diff-filter=A", "--name-only", "--format=",
                            "origin/main", "--", "data/recipes"], cwd=repo, capture_output=True, text=True).stdout
    facts_today = sum(1 for line in added.split() if _RECIPE.match(line) and "status: build-target" in (show("origin/main", line) or ""))
    out = {"checks": checks, "behind_by": int(cmp.get("behind_by") or 0), "files": files,
           "bookkeeping_ok": ok, "facts_today": facts_today}
    if kinds.kind_of(str(pr.get("headRefName") or "")) == "bf":
        out["backfill"] = _rederive(files, show, n, today)
        out["fields_today"] = _fields_today(repo, today)
    elif kinds.kind_of(str(pr.get("headRefName") or "")) == "lab":
        out["lab"] = _lab_check(files, show, n)
        out["lab_today"] = _lab_today(repo, today)
    elif {l.get("name") for l in pr.get("labels") or []} & {DATA_LABEL}:
        out["recheck"] = _recheck(files, show, n)
    return out


_SKEW: dict = {}


def _skew() -> dict | None:
    """check_claims' closure here (the tag, in CI) against main's (--state-root): a FAIL while they differ is
    INCONCLUSIVE (a held PR times out as jr-timeout and is regenerated after the tag moves; never a veto). Without a
    state root this code IS main's, so there is no skew to measure. Computed once per run."""
    if "v" not in _SKEW:
        import trusted_closure
        _SKEW["v"] = None if STATE == REPO else \
            trusted_closure.verdict_skew("scripts/check_claims.py", REPO, trusted_closure.read_dir(STATE))
    return _SKEW["v"]


def load_switches(state_root: Path, environ) -> dict:
    """The switches: main's jr/autonomy.json (from the state root) and the JR_* kill variables."""
    autonomy = json.loads((state_root / "jr" / "autonomy.json").read_text(encoding="utf-8"))
    return {"autonomy": autonomy, "env": {k.kill_variable: environ.get(k.kill_variable, "") for k in kinds.KINDS.values()}}


def _recheck(files: list, show, n: int) -> dict:
    """Every build-target recipe the PR adds, judged by main's checker (this checkout) against main's catalog,
    the firmware record read from the PR (a new firmware rides in it) or main."""
    import check_claims
    import claims_pio_sources as src
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    res = {"facts": 0, "pass": 0, "problems": []}
    added = [f["path"] for f in files if _RECIPE.match(f["path"]) and f["status"] == "added"]
    if not added:
        return res
    boards, _ = check_claims._catalog(STATE / "data")
    names = src.product_names(STATE / "data")
    http = src.Http()
    index = src.PlatformIndex(http)
    for path in added:
        text = show(f"pr/{n}", path)
        fm = parse_frontmatter_text(text)[0] if text else None
        if not fm or fm.get("status") != "build-target":
            continue
        res["facts"] += 1
        fw_path = f"data/firmware/{fm.get('firmware')}/firmware.md"
        fw_text = show(f"pr/{n}", fw_path) or show("origin/main", fw_path)
        fw = parse_frontmatter_text(fw_text)[0] if fw_text else {}
        r = check_claims.apply_skew([check_claims.check_recipe(fm, fw or {}, boards, http, index, names=names)], _skew())[0]
        if r["verdict"] == check_claims.PASS:
            res["pass"] += 1
        else:
            res["problems"].append(f"{r['id']}: {r['verdict']} {'; '.join(r['reasons'][:2])}"[:200])
    return res


def _lab_check(files: list, show, n: int) -> dict:
    """Every recipe a lab PR modifies, re-checked by main's check_lab (this checkout) against main's lab_boards.json:
    the lab's fields only, the asset re-fetched and re-hashed, the log re-fetched and re-judged."""
    import check_lab
    res = {"recipes": 0, "pass": 0, "inconclusive": 0, "problems": []}
    boards = json.loads((STATE / "jr" / "lab_boards.json").read_text(encoding="utf-8"))
    for f in files:
        if not (_RECIPE.match(f["path"]) and f["status"] == "modified"):
            continue
        res["recipes"] += 1
        r = check_lab.check_recipe(show("origin/main", f["path"]) or "", show(f"pr/{n}", f["path"]) or "",
                                   boards=boards, fetch=check_lab.default_fetch)
        if r["result"] == check_lab.PASS:
            res["pass"] += 1
        else:
            res["inconclusive"] += r["result"] == check_lab.INCONCLUSIVE
            res["problems"].append(f"{f['path']}: {r['result']} {'; '.join(r['problems'][:2])}"[:200])
    return res


def _lab_today(repo: Path, today: str) -> int:
    """Recipes main's lab PRs changed today (the daily cap): commits touching docs/lab/*/result.json since 00:00Z."""
    out = subprocess.run(["git", "log", "--since", f"{today}T00:00:00Z", "--name-only", "--format=", "origin/main",
                          "--", "docs/lab"], cwd=repo, capture_output=True, text=True).stdout
    return sum(1 for line in out.split() if line.endswith("/result.json"))


def _rederive(files: list, show, n: int, today: str) -> dict:
    """Re-derive every board the backfill PR changes, from main's code (this checkout) on the live pages."""
    import check_claims
    import board_backfill
    res = {"boards": 0, "pass": 0, "fields": 0, "problems": []}
    for f in files:
        if not _BOARD.match(f["path"]):
            continue
        res["boards"] += 1
        base, head = show("origin/main", f["path"]), show(f"pr/{n}", f["path"])
        r = check_claims.check_board_backfill(base or "", head or "", STATE / "data", board_backfill.default_fetch, today) \
            if base and head else {"verdict": "INCONCLUSIVE", "id": f["path"], "reasons": ["unreadable at a ref"]}
        if r is not None:
            r = check_claims.apply_skew([r], _skew())[0]
        if r is None:
            res["problems"].append(f"{f['path']}: no backfilled field")
            continue
        if r["verdict"] == check_claims.PASS:
            res["pass"] += 1
            res["fields"] += len(r.get("fields") or [])   # the gated fields the checker judged (a photo in a block too)
        else:
            res["problems"].append(f"{r['id']}: {r['verdict']} {'; '.join(r['reasons'][:2])}"[:200])
    return res


def _fields_today(repo: Path, today: str) -> int:
    """Gated fields added to board.md files on main since 00:00 UTC, by the checker's own rule (check_claims.added_fields:
    a photo put into an existing `images` block counts, as every gated field does): each first-parent commit of main
    against its first parent, every board.md it adds or modifies."""
    import check_claims
    from esp_atlas_core.frontmatter import parse_frontmatter_text

    def git(*args) -> str:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True).stdout

    def front(ref: str, path: str) -> dict:
        text = git("show", f"{ref}:{path}")
        return parse_frontmatter_text(text)[0] if text else {}       # absent at the parent: a new board
    total = 0
    for sha in git("log", "--first-parent", "--since", f"{today}T00:00:00Z", "--format=%H", "origin/main").split():
        for path in git("diff", "--name-only", "--diff-filter=AM", f"{sha}^1", sha, "--", "data/boards").split():
            if _BOARD.match(path):
                added = check_claims.added_fields(front(f"{sha}^1", path), front(sha, path))
                total += sum(1 for k in added if k in check_claims.BACKFILL_FIELDS)
    return total


def act(gh, slug: str, d: dict) -> str:
    n = str(d["pr"])
    if d["action"] == "merge":
        try:
            return gh("pr", "merge", n, "--repo", slug, "--merge", "--match-head-commit", d["head"])
        except Exception as e:  # noqa: BLE001 — refused: only an out-of-date head is ours to fix
            if re.search(r"not up to date|out of date|behind", str(e), re.I):
                return gh("api", "-X", "PUT", f"repos/{slug}/pulls/{n}/update-branch", "-f", f"expected_head_sha={d['head']}")
            raise
    if d["action"] == "update-branch":
        # REST, not `gh pr update-branch` (the runner's gh 2.46 has none); expected_head_sha refuses a moved head
        return gh("api", "-X", "PUT", f"repos/{slug}/pulls/{n}/update-branch", "-f", f"expected_head_sha={d['head']}")
    if d["action"] == "close-timeout":
        gh("pr", "edit", n, "--repo", slug, "--add-label", TIMEOUT_LABEL)
        gh("pr", "comment", n, "--repo", slug, "--body", f"{TIMEOUT_MARKER}\nClosed by jr-data-merge: {d['why']}. "
                                                         "A timeout, not a rejection: its facts are re-queued.")
        return gh("pr", "close", n, "--repo", slug)
    return ""


# --- deploy confirmation: a merged backfill is done only when the live page shows it (2026-11-26) ----------------

DEPLOYED_MARKER = "<!-- jr-data-merge deployed -->"
UNCONFIRMED_MARKER = "<!-- jr-data-merge deploy-unconfirmed -->"
REVALIDATE_AFTER_MIN, INCIDENT_AFTER_MIN = 45, 120
_BOARD_ID = re.compile(r"^data/boards/[^/]+/([^/]+)/board\.md$")


def _added_fields(base_md: str, head_md: str) -> dict:
    """What a merged backfill added, by the checker's own rule (a photo put into an existing `images` block too)."""
    import check_claims
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    fb, _ = parse_frontmatter_text(base_md or "")
    fh, _ = parse_frontmatter_text(head_md or "")
    return {k: fh[k] for k in check_claims.added_fields(fb, fh)}


def confirm_delivery(gh, slug: str, pr: dict, *, now: str, show, live, revalidate) -> str:
    """One merged backfill PR: "done" (already marked), "confirmed" (every added field is on the live API: marked),
    "waiting" (not live yet, under REVALIDATE_AFTER_MIN), "revalidated" (the catalog purge was asked again; it is
    the repair for stale serving and is retried every run while the delivery is unconfirmed, inside the 3-day
    window), "unconfirmed" (still not live after INCIDENT_AFTER_MIN: one marker comment names the missing fields;
    never a CI heal incident, which has no prompt or resolver for a deploy — review BLOCK of #2129)."""
    if any(DEPLOYED_MARKER in str((c or {}).get("body") or "") for c in pr.get("comments") or []):
        return "done"
    sha = (pr.get("mergeCommit") or {}).get("oid")
    missing = []
    for f in pr.get("files") or []:
        m = _BOARD_ID.match(f.get("path") or "")
        if not m:
            continue
        want = _added_fields(show(f"{sha}^1", f["path"]), show(sha, f["path"]))
        got = (live(m.group(1)) or {}).get("frontmatter") or {}
        missing += [f"{m.group(1)}.{k}" for k, v in want.items() if got.get(k) != v]
    n = str(pr["number"])
    if not missing:
        gh("pr", "comment", n, "--repo", slug, "--body", f"{DEPLOYED_MARKER}\nLive on esp-atlas.com: every backfilled "
                                                         f"field is served by /api/parts at {now}.")
        return "confirmed"
    minutes = _hours(pr.get("mergedAt") or now, now) * 60
    if minutes < REVALIDATE_AFTER_MIN:
        return "waiting"
    res = revalidate() or {}
    if minutes < INCIDENT_AFTER_MIN:
        return "revalidated"
    if not any(UNCONFIRMED_MARKER in str((c or {}).get("body") or "") for c in pr.get("comments") or []):
        why = res.get("skipped") or res.get("error") or ("purge ok" if res.get("ok") else "purge result unknown")
        gh("pr", "comment", n, "--repo", slug, "--body", f"{UNCONFIRMED_MARKER}\nNot live {int(minutes)} min after merge: "
                                                         f"{', '.join(missing[:8])}. Catalog purge: {why}. "
                                                         "jr-data-merge keeps purging and checking for 3 days.")
    return "unconfirmed"


def _live_part(board_id: str) -> dict | None:
    import urllib.request
    try:
        with urllib.request.urlopen(f"https://esp-atlas.com/api/parts/{board_id}", timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 — unreadable: not confirmed, decided again next run
        return None


def _revalidate() -> dict:
    import os
    sys.path.insert(0, str(REPO / "jr"))
    import publish
    return publish.revalidate_catalog(os.environ.get("REVALIDATE_SECRET"))


def confirm_deliveries(gh, slug: str, now: str) -> list:
    """Every backfill PR merged in the last 3 days that is not yet marked deployed."""
    since = (datetime.fromisoformat(now.replace("Z", "+00:00")) - timedelta(days=3)).strftime("%Y-%m-%d")
    prs = _gh_json(gh, "pr", "list", "--repo", slug, "--state", "merged", "--label", DATA_LABEL, "--search",
                   f"merged:>={since}", "--json", "number,headRefName,mergeCommit,mergedAt,comments,files") or []

    def show(ref, path):
        p = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=REPO, capture_output=True, text=True)
        return p.stdout if p.returncode == 0 else ""
    out = []
    for pr in prs:
        if kinds.kind_of(str(pr.get("headRefName") or "")) != "bf":
            continue
        try:
            out.append((pr["number"], confirm_delivery(gh, slug, pr, now=now, show=show, live=_live_part,
                                                       revalidate=_revalidate)))
        except Exception as e:  # noqa: BLE001 — one delivery never stops the others
            out.append((pr["number"], f"unreadable: {type(e).__name__}"))
    return out


def main(argv=None) -> int:
    import os
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="act; without it, only print the decisions")
    ap.add_argument("--repo-slug", default=os.environ.get("GITHUB_REPOSITORY", "fcavalcantirj/esp-atlas"))
    ap.add_argument("--state-root", default=None, help="main's checkout: the switches and the catalog (CI: main/)")
    args = ap.parse_args(argv)
    global STATE
    STATE = Path(args.state_root).resolve() if args.state_root else REPO
    gh = demand_canary.default_gh
    switches = load_switches(STATE, os.environ)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prs = _gh_json(gh, "pr", "list", "--repo", args.repo_slug, "--state", "open", "--limit", "100", "--json",
                   "number,headRefName,headRefOid,baseRefName,author,isCrossRepository,labels,createdAt,isDraft,"
                   "autoMergeRequest") or []
    mine = [p for p in prs if {l.get("name") for l in p.get("labels") or []} & {DATA_LABEL, QUARANTINE_LABEL}]
    print(f"jr-data-merge {'APPLY' if args.apply else 'dry run'} at {now}: {len(mine)} labelled PR(s)")
    for p in sorted(mine, key=lambda x: x["number"]):
        try:
            st = gather(gh, args.repo_slug, p)
        except Exception as e:  # noqa: BLE001 — one unreadable PR never stops the others (review of #2126)
            print(f"  #{p.get('number')} skip: state unreadable ({type(e).__name__}: {str(e)[:160]})")
            continue
        d = decide(p, st, switches=switches, now=now)
        print(f"  #{d['pr']} {d['action']}{': ' + d['why'] if d['why'] else ''}")
        if args.apply and d["action"] in ("merge", "update-branch", "close-timeout"):
            act(gh, args.repo_slug, d)
            if d["action"] == "merge":
                break                                         # one merge per run: main moved, the rest re-check
    for p in sorted((p for p in prs if p not in mine), key=lambda x: x["number"]):
        d = decide_held(p, now=now)
        if d["action"] == "skip" and kinds.kind_of(str(p.get("headRefName") or "")) not in ("tick", "demand"):
            continue                                          # not an AUTO kind: not this coordinator's business
        print(f"  #{d['pr']} held: {d['action']}{': ' + d['why'] if d['why'] else ''}")
        if args.apply and d["action"] == "close-timeout":
            act(gh, args.repo_slug, d)
    if args.apply:
        for n, outcome in confirm_deliveries(gh, args.repo_slug, now):
            print(f"  deploy #{n}: {outcome}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
