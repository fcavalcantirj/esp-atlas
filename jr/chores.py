"""EspAtlas Jr — chores: the routine work a person used to do on open PRs (SPEC-jr-self-heal.md §1d).

Owner, 2026-11-18: "make jr automatically do chores. site must be self sufficient." That night 8 of 31 open
PRs conflicted with main and every agent BLOCK waited for a person. The hourly tick calls `run` after its
own work. Deterministic: no model here; the fixing is the heal delegate's, on the PR's own branch.

- A code PR (same repository, not draft, based on main, not a Jr tick or demand branch: those have their own
  refresh and retry) that GitHub reports DIRTY → a `conflict:#n` incident.
- A PR labelled `needs-human` whose newest agent-review verdict for its CURRENT head is BLOCK → a
  `review-fix:#n` incident carrying the findings. A BLOCK for an older head is stale: the agent re-judges first.
- Every live chore incident whose condition cleared, or whose PR closed, is resolved; a PR the fix led to
  merge resets the ack brake (ci_watch.Store.pr_fix_progress).
- Once a UTC day from DIGEST_HOUR, one line to the owner (`daily`): the last 24 h of merges by Jr vs by a
  person, what still needs a human, and the run of consecutive self-sufficient days. That line is the audit
  after the fact, and the only place "self-sufficient" may be claimed.
Incidents are recorded always; they reach the delegate only through `ci_watch.py claim --pr-fix` and the
`pr_fix_dispatch` switch. Never raises: a failure is `{"status": "unavailable"}`.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta
import os
from pathlib import Path

import agent_review
import ci_watch
import kinds   # jr/kinds.py: branch prefixes, labels, switches and timeouts (human-only)
import pending_prs
import publish

SKIP_PREFIXES = (kinds.TICK_PREFIX, kinds.RESEARCH_PREFIX)   # review_refresh and the demand retry own those
CONTENT_PREFIXES = SKIP_PREFIXES                 # Jr's catalog PRs: a red check on one is healed on MAIN
HUMAN_LABEL = "needs-human"
DEMAND_PREFIX = kinds.DEMAND_PREFIX
DIGEST_HOUR = 12
PR_FIELDS = ("number,headRefName,headRefOid,mergeStateStatus,isDraft,labels,baseRefName,isCrossRepository,updatedAt,"
             "createdAt,statusCheckRollup,autoMergeRequest")


# GitHub computes mergeability lazily: the first listing after main moves answers UNKNOWN for most PRs
# (2026-11-19, measured: 17 of 25 UNKNOWN, 12 s later 6 CONFLICTING). A listing with UNKNOWN in it is read again.
SLEEP = time.sleep
SETTLE_WAIT, SETTLE_TRIES = 10, 3
REQUIRED_LABELS = {"agent-pass": "0E8A16", "needs-human": "B60205", "review-fallback": "FBCA04", kinds.HEAL_LABEL: "D93F0B"}


def list_settled(fetch, unknown, tries: int = SETTLE_TRIES, wait: int = SETTLE_WAIT):
    """`fetch()` -> a PR list or None; read again (after `wait` s) while `unknown(pr)` holds for any PR, at most
    `tries` listings in all. The last listing is returned as it is: a PR still unknown is simply not judged."""
    prs = fetch()
    for _ in range(max(tries, 1) - 1):
        if prs is None or not any(unknown(p) for p in prs):
            break
        SLEEP(wait)
        again = fetch()
        if again is None:
            break
        prs = again
    return prs


def ensure_labels(gh, store: ci_watch.Store, now: str) -> list[str]:
    """Once a UTC day: create every label the machine needs that the repository lacks (2026-11-19: four were
    missing and every `gh pr edit --add-label` would have raised). Best-effort; returns the names created."""
    day = now[:10]
    data = store._load()
    if data.get("labels_day") == day:
        return []
    have = ci_watch._json(gh, "label", "list", "--limit", "200", "--json", "name")
    if have is None:
        return []
    names = {str(l.get("name")) for l in have if isinstance(l, dict)}
    created = []
    for name, color in REQUIRED_LABELS.items():
        if name not in names and getattr(gh("label", "create", name, "--color", color), "returncode", 1) == 0:
            created.append(name)
    data = store._load()
    data["labels_day"] = day
    store._save(data)
    return created


def _labels(pr: dict) -> set:
    return {(l.get("name") if isinstance(l, dict) else l) for l in (pr.get("labels") or [])}


def _eligible(pr: dict) -> bool:
    return (not pr.get("isDraft") and not pr.get("isCrossRepository") and pr.get("baseRefName") == "main"
            and bool(pr.get("headRefOid")) and not str(pr.get("headRefName") or "").startswith(SKIP_PREFIXES))


def _red_required(pr: dict, required: list) -> list[tuple[str, str, str]]:
    """(check, run id, job id) of every REQUIRED check that FAILED at the PR's head. Cancelled/timed-out
    runs and non-required checks (sources-live, a cited site blinking) are never a chore."""
    out = []
    for c in pr.get("statusCheckRollup") or []:
        if c.get("name") in required and str(c.get("conclusion") or "").upper() == ci_watch.FAILURE:
            m = ci_watch._RUN_JOB.search(str(c.get("detailsUrl") or ""))
            if m:
                out.append((c["name"], m.group(1), m.group(2)))
    return out


def _main_green(gh, slug: str, check: str) -> bool:
    """main's newest run of `check` completed successfully. Unreadable or absent → False."""
    data = ci_watch._json(gh, "api", f"repos/{slug}/commits/main/check-runs?check_name={check}&per_page=20")
    runs = [r for r in (data or {}).get("check_runs") or [] if r.get("name") == check] if isinstance(data, dict) else []
    if not runs:
        return False
    newest = max(runs, key=lambda r: str(r.get("started_at") or ""))
    return newest.get("status") == "completed" and newest.get("conclusion") == "success"


def red_prs(gh, slug: str, prs: list, store: ci_watch.Store, dry_run: bool, now: str | None = None) -> dict:
    """A red required check on any open PR (2026-11-19: tick PR #1828 sat red; ci_watch only declares a tick
    break when the two NEWEST tick PRs fail alike). In order, once per PR and FAILURE (never per head: main
    moves hourly, so per-head memory looped rerun → update → rerun with no incident, review BLOCK of #1857):
    (1) rerun the failed jobs (a flake clears itself); (2) still red and behind main → merge main into it (the
    fix may be on main already: a heal PR, any PR); (3) still red → a Jr content PR is one `pr-red:` heal incident on main per failing
    test (the delegate fixes main's code or test, never the data; the PRs are evidence), a code PR is a
    `ci-fix:#n`, fixed in place. Returns {"reruns", "verdicts", "fingerprints", "update_branch"}."""
    out = {"reruns": [], "verdicts": [], "fingerprints": set(), "update_branch": []}
    candidates = [p for p in prs if not p.get("isDraft") and not p.get("isCrossRepository")
                  and p.get("baseRefName") == "main" and p.get("headRefOid")]
    if not any(p.get("statusCheckRollup") for p in candidates):
        return out
    required = ci_watch.required_checks(gh, slug) or []
    data = store._load() if not dry_run else {}
    seen = data.get("reruns") or {}
    updated = data.get("updated_branch") or {}
    # a PR whose fix the delegate is working on is never moved under it (its push must fast-forward)
    in_flight = {((r["context"].get("evidence") or {}).get("pr")) for r in (data.get("incidents") or {}).values()
                 if ci_watch.is_pr_fix(r) and r["state"] in ("dispatched", "pushed")}
    # a pr-red heal that MERGED earns the red PRs one more merge of main (its fix is on main now)
    healed = {r["fingerprint"] for r in (data.get("incidents") or {}).values()
              if str(r["context"].get("check") or "").startswith(ci_watch.PR_RED_CHECK) and r.get("merged")}
    groups: dict = {}
    for p in candidates:
        n, head, branch = p["number"], p["headRefOid"], p["headRefName"]
        for check, run_id, job_id in _red_required(p, required)[:1]:
            parsed = ci_watch.parse_job_log(ci_watch._job_log(gh, slug, job_id))
            content = branch.startswith(CONTENT_PREFIXES)
            fp = (ci_watch.fingerprint(check, parsed) or ci_watch.hashlib.sha256(f"pr-red\n{check}".encode()).hexdigest())
            if content:
                out["fingerprints"].add(fp)          # still a live break until the PR is green
            # the memory key is the failing NODE, not the fingerprint: an assertion line can carry a tmp path or a
            # uuid that changes every run, and a key that never matches loops forever (2nd review of #1857)
            key = f"{n}:{check}:{parsed.failed or parsed.error or '?'}"
            if key not in seen:
                out["reruns"].append((n, run_id))
                seen[key] = run_id
                continue
            ukey = key if key not in updated or fp not in healed else f"{key}:after-heal"
            if ukey not in updated and n not in in_flight and _behind_main(gh, slug, head):
                out["update_branch"].append((n, head))
                updated[ukey] = head
                continue
            # a fix that reached main through ANY PR (2026-11-25: #2084 fixed #2053's red test, no Jr heal merged,
            # #2053 stayed red and its incident was abandoned): once per PR, failure and UTC day, merge main in
            # again when main's same check is green there. Daily, so main moving hourly never loops it.
            gkey = f"{key}:main-green:{ci_watch._utc_day(now)}" if now else None
            if (gkey and gkey not in updated and n not in in_flight and _behind_main(gh, slug, head)
                    and _main_green(gh, slug, check)):
                out["update_branch"].append((n, head))
                updated[gkey] = head
                continue
            if content:
                g = groups.setdefault(fp, {"check": check, "parsed": parsed, "prs": []})
                g["prs"].append(n)
            elif _eligible(p):
                out["verdicts"].append(ci_watch.pr_fix_verdict("ci-fix", n, branch, head, {
                    "check": check, "failed": parsed.failed, "assertion": parsed.assertion,
                    "log_excerpt": (parsed.excerpt or "")[-4000:]}))
    for fp, g in groups.items():
        parsed = g["parsed"]
        out["verdicts"].append(ci_watch.Verdict(
            kind="incident", source="pr", check=f"{ci_watch.PR_RED_CHECK}#{g['prs'][0]}:{g['check']}", fingerprint=fp,
            failed=parsed.failed, assertion=parsed.assertion, error=parsed.error, log_excerpt=(parsed.excerpt or "")[-4000:],
            kind_detail="pr-red", evidence={"prs": sorted(g["prs"]), "check": g["check"]}))
    if not dry_run:
        data = store._load()
        data["reruns"] = dict(list(seen.items())[-300:])
        data["updated_branch"] = dict(list(updated.items())[-300:])
        store._save(data)
    return out


# --- canary retry ---------------------------------------------------------------------------------------
# A canary (scripts/demand_canary.py, scripts/tick_canary.py) runs only on a pull-request event. A Jr content
# PR it did not merge (capped today, a quoted page that did not answer, a guard fixed on main since) was never
# looked at again: these chores skip such branches and the tick refreshes only its own CONFLICTING tick PRs
# (2026-11-19: demand PR #1846, judged once on Nov 18). Each gets one more look per UTC day.
RETRY_LANES = {kinds.RESEARCH_PREFIX: (kinds.KINDS["research"].switch_flag, "demand-canary"),
               kinds.TICK_PREFIX: (kinds.KINDS["tick"].switch_flag, "tick-canary")}
RETRY_PER_TICK = 2


def _ok(p) -> bool:
    return getattr(p, "returncode", 1) == 0


def _label(gh, n, label: str) -> bool:
    """Put `label` on PR n: `gh pr edit`, then the REST issues endpoint (publish._apply_label). On the runner only the
    second works (2026-12-10: gh 2.46 asks GraphQL for read:org fields, Jr's token is public_repo only), and a
    `pr edit`-only label had kept every 72 h expiry from closing anything since it shipped."""
    return publish._apply_label(str(n), label, gh=gh)[0]


def canary_retry(gh, slug: str, prs: list, store: ci_watch.Store, now: str, dry_run: bool,
                 autonomy_path: Path = ci_watch.AUTONOMY_PATH) -> dict:
    """One more canary decision for an open Jr content PR, at most once per PR per UTC day and RETRY_PER_TICK
    per tick, oldest first; only for a lane whose switch in jr/autonomy.json is true. A demand PR behind main
    is merged with main (a new event: main's current guards and canary judge it); otherwise the failed jobs of
    its last run are rerun (the canary behind them follows), or the canary job alone. A tick PR is only ever
    rerun: jr/review_refresh.py owns its merges with main. Left alone: needs-human, a red REQUIRED check on a
    PR that is not a draft (red_prs' business; it never looks at drafts), checks still running, no run at all, a
    fork, another base, an AUTO-route tick PR, a PR whose fix the delegate is working on. The day's memory is
    written BEFORE each call (the tick's GitHub budget can end the run between two calls; review BLOCK of #1874),
    so a retry that was sent, refused or cut short is never sent twice in a day.
    Returns {"update_branch": [(n, head)], "rerun": [(n, run id)], "failed": [n]}."""
    out = {"update_branch": [], "rerun": [], "failed": []}
    try:
        flags = json.loads(Path(autonomy_path).read_text())
    except (OSError, ValueError):
        return out
    lanes = {prefix: job for prefix, (flag, job) in RETRY_LANES.items() if isinstance(flags, dict) and flags.get(flag) is True}
    data = store._load()
    seen, day = dict(data.get("canary_retry") or {}), ci_watch._utc_day(now)
    in_flight = {((r["context"].get("evidence") or {}).get("pr")) for r in (data.get("incidents") or {}).values()
                 if ci_watch.is_pr_fix(r) and r["state"] in ("dispatched", "pushed")}
    required = None
    for p in sorted(prs, key=lambda p: int(p.get("number") or 0)):
        if len(out["update_branch"]) + len(out["rerun"]) + len(out["failed"]) >= RETRY_PER_TICK:
            break
        n, head, branch = p.get("number"), p.get("headRefOid"), str(p.get("headRefName") or "")
        if kinds.kind_of(branch) == "resolver":
            continue                        # code under the research prefix: the code lane's, no canary to retry (2026-12-04)
        prefix = next((x for x in lanes if branch.startswith(x)), None)
        rollup = [c for c in p.get("statusCheckRollup") or [] if c.get("name")]          # check runs, not statuses
        if (prefix is None or not head or p.get("isCrossRepository") or p.get("baseRefName") != "main"
                or HUMAN_LABEL in _labels(p) or n in in_flight or seen.get(str(n)) == day or not rollup
                or any(str(c.get("status") or "COMPLETED").upper() != "COMPLETED" for c in rollup)):
            continue
        if prefix == kinds.TICK_PREFIX and (p.get("isDraft") or kinds.REVIEW_LABEL not in _labels(p)):
            continue
        if required is None:
            required = ci_watch.required_checks(gh, slug) or []
        if _red_required(p, required) and not p.get("isDraft"):
            continue
        # the run that holds this lane's canary: a failure in another workflow's run (the agent review, a
        # deploy preview) is not what stands between the PR and its canary
        runs = {id(c): ci_watch._RUN_JOB.search(str(c.get("detailsUrl") or "")) for c in rollup}
        canary = next((runs[id(c)] for c in rollup if c.get("name") == lanes[prefix] and runs[id(c)]), None)
        if canary is None:
            continue
        canary_skipped = any(c.get("name") == lanes[prefix] and str(c.get("conclusion") or "").upper() == "SKIPPED"
                             for c in rollup)
        failed = [c for c in rollup if str(c.get("conclusion") or "").upper() == ci_watch.FAILURE
                  and runs[id(c)] and runs[id(c)].group(1) == canary.group(1)]
        if prefix == kinds.RESEARCH_PREFIX and _behind_main(gh, slug, head):
            kind, call = "update_branch", ("api", "-X", "PUT", f"repos/{slug}/pulls/{n}/update-branch", "-f", f"expected_head_sha={head}")
        elif failed and canary_skipped:
            # a job the canary needs failed, so the canary never ran: rerunning the failed jobs runs it too.
            # When the canary DID run, a failure beside it (sources-live, a cited site blinking) is not in its
            # way, and `--failed` would rerun that job every day and never the canary (2nd review of #1874).
            kind, call = "rerun", ("run", "rerun", canary.group(1), "--failed")
        else:
            kind, call = "rerun", ("api", "-X", "POST", f"repos/{slug}/actions/jobs/{canary.group(2)}/rerun")
        if not dry_run:
            data = store._load()                       # fresh each time: the other chores write this store too
            # only today's entries are kept: the store is saved with sorted keys, so trimming by position
            # dropped the LOWEST PR number, and a stuck old PR was retried every tick (2nd review of #1874)
            today = {k: v for k, v in (data.get("canary_retry") or {}).items() if v == day}
            data["canary_retry"] = {**today, str(n): day}
            store._save(data)
        if dry_run or _ok(gh(*call)):
            out[kind].append((n, head) if kind == "update_branch" else (n, canary.group(1)))
        else:
            out["failed"].append(n)
    return out


SNAPSHOT_PREFIX = kinds.DEMAND_PREFIX


def refresh_snapshots(gh, slug: str, prs: list, store: ci_watch.Store, now: str, dry_run: bool) -> list:
    """A demand snapshot's owner is the publisher's auto-merge (#2057, 2026-11-26). Under strict protection a BEHIND
    PR never merges by itself, so a same-repo `jr/demand-*` PR on main that is BEHIND, has its merge armed and every
    REQUIRED check passed gets main merged in: once per PR per UTC day (the day is remembered before the call).
    Anything else (red, running, not armed, needs-human) is left to its owner. [n] updated (or would be)."""
    day, out, required = ci_watch._utc_day(now), [], None
    for p in sorted(prs, key=lambda p: int(p.get("number") or 0)):
        n, head = p.get("number"), p.get("headRefOid")
        if (not str(p.get("headRefName") or "").startswith(SNAPSHOT_PREFIX) or p.get("isDraft")
                or p.get("isCrossRepository") or p.get("baseRefName") != "main" or not head
                or p.get("mergeStateStatus") != "BEHIND" or not p.get("autoMergeRequest") or HUMAN_LABEL in _labels(p)):
            continue
        if required is None:
            required = ci_watch.required_checks(gh, slug) or []
        rollup = {c.get("name"): c for c in p.get("statusCheckRollup") or [] if c.get("name")}
        if not required or any(str((rollup.get(r) or {}).get("conclusion") or "").upper() != "SUCCESS" for r in required):
            continue
        data = store._load()
        seen = dict(data.get("snapshot_refresh") or {})
        if seen.get(str(n)) == day:
            continue
        if not dry_run:
            data["snapshot_refresh"] = {**{k: v for k, v in seen.items() if v == day}, str(n): day}
            store._save(data)
            gh("api", "-X", "PUT", f"repos/{slug}/pulls/{n}/update-branch", "-f", f"expected_head_sha={head}")
        out.append(n)
    return out


GAVE_UP = ("Jr's fix agent has tried this PR {n} times and it is still not mergeable ({kind}). Jr stops here and "
           "does not try again for {days} days. Nobody is waited on: the author decides what happens next.")


def _give_up_on_pr(gh, rec: dict) -> bool:
    """The third time the same PR needs the same kind of fix, Jr says so on the PR once and moves on. A PR Jr
    opened itself (a heal) is closed as a TIMEOUT, never an unmarked close (slice 2 PR D, 2026-11-29): the jr-timeout
    label, then the coordinator marker with reason=gave-up and that text, then the close, each step checked; a step
    that fails closes nothing (a failed label still leaves the plain text for a person). A person's PR stays open
    for its author, with the text. Returns whether a heal PR was closed."""
    ev = rec["context"].get("evidence") or {}
    n, branch = ev.get("pr"), str(ev.get("pr_branch") or "")
    if not n:
        return False
    text = GAVE_UP.format(n=ci_watch.MAX_PER_FINGERPRINT, kind=rec["context"].get("kind_detail") or "fix",
                          days=ci_watch.ABANDON_DAYS)
    if not branch.startswith(kinds.HEAL_PREFIX):
        gh("pr", "comment", str(n), "--body", text)
        return False
    if not _label(gh, n, kinds.TIMEOUT_LABEL):
        gh("pr", "comment", str(n), "--body", text)
        return False
    if not _ok(gh("pr", "comment", str(n), "--body", f"{kinds.TIMEOUT_MARKER}\n{pending_prs.GAVE_UP_REASON}\n{text}")):
        return False
    return _ok(gh("pr", "close", str(n)))


# --- Jr's own tick PRs never wait for a person ----------------------------------------------------------------
# A review-routed tick PR merges by itself when scripts/receipt_guard.py can vouch for every recipe it adds
# (the tick canary; no daily cap since 2026-12-10). One the guard cannot vouch for used to sit open until a person read it
# (2026-11-19: four of them, 25 to 38 hours old). After EXPIRE_HOURS Jr asks the same guard once more and, when
# it still says no, closes the PR with the reasons. That close is a TIMEOUT, never a veto (only a person's close
# vetoes; Jr full-autonomy slice 1, 2026-11-29): the jr-timeout label, then the coordinator marker with
# reason=expired, then the close. jr/pending_prs.py holds what it proposed for EXPIRED_HOLD_DAYS (a cooldown), so Jr
# does not propose the same unverifiable thing every 72 h, and releases it after. An eligible PR is never closed
# here: the canary merges it at its next run. A PR red on a REQUIRED check at its head is not eligible, whatever the
# guard says: the canary never merges it (2026-12-13: #2768 `schema` red, #2730 `ledger-guard` red, both kept for good
# and holding their firmware). An unreadable upstream, or a label or marker comment that cannot be posted, closes
# nothing; an unreadable required-check list never closes or keeps a PR the guard vouches for, while a guard problem
# closes the PR whatever that list says. Backfill and build-target PRs are never touched: their owner is jr-data-merge.
REPO = Path(__file__).resolve().parent.parent
EXPIRE_HOURS, EXPIRE_PER_TICK = kinds.KINDS["tick"].timeout_hours, 2
EXPIRED = ("Jr closes this tick PR after {hours} h: the evidence check cannot vouch for everything it adds, so "
           "nothing here may merge without a person, and Jr does not wait for one.\n\n{why}\n\n"
           "This is a timeout, not a rejection: Jr does not propose these firmware again for {days} days, then "
           "they come back by themselves when the upstream's evidence allows. A person who has verified it can "
           "reopen and merge it.")
EXPIRED_RED = ("Jr closes this tick PR after {hours} h: a required check is red at its head, so the tick canary can "
               "never merge it, and Jr does not wait for a person.\n\n{why}\n\n"
               "This is a timeout, not a rejection: Jr does not propose these firmware again for {days} days, then "
               "they come back by themselves. A person who has fixed it can reopen and merge it.")
# Jr's own heal PRs (jr/kinds.py `heal`, 2026-12-13): one the agent review BLOCKed at its current head is closed the
# same way after the kind's timeout. Measured: #2767 and #2773 changed only docs/incidents/*.md, were BLOCKed, and
# nothing ever closed them. A PASS at the head is left for the code canary; no verdict at the head (a fix pushed late
# and not judged yet, or the review lane down) waits: an unreviewed fix is never closed, and with one live record per
# fingerprint no new heal would be dispatched for it.
HEAL_EXPIRE_HOURS = kinds.KINDS["heal"].timeout_hours
HEAL_EXPIRED = ("Jr closes this heal PR after {hours} h: the agent review blocked its current head ({verdict}), "
                "so it cannot merge without a person, and Jr does not wait for one.\n\n"
                "This is a timeout, not a rejection. A person who has verified the fix can reopen and merge it.")


RECHECK_FIELDS = "headRefOid,state,isDraft,baseRefName"


def _recheck(gh, n, head, fields: str = RECHECK_FIELDS, label: str | None = None, still=None) -> str:
    """PR n read again (`fields`): "same" (OPEN, not a draft, based on main, its head still `head`, the listed head
    every verdict and red check was read at, carrying `label` when one is named, and `still(doc)` true: the reason for
    the close still holds), "changed", or "unreadable" (the PR, or what `still` reads, cannot be read: None)."""
    d = ci_watch._json(gh, "pr", "view", str(n), "--json", fields)
    if not isinstance(d, dict) or not d.get("state") or not d.get("headRefOid"):
        return "unreadable"
    same = (d.get("state") == "OPEN" and not d.get("isDraft") and d.get("baseRefName") == "main"
            and str(d.get("headRefOid")).lower() == str(head or "").lower() and (label is None or label in _labels(d)))
    if not same:
        return "changed"
    held = True if still is None else still(d)
    return "unreadable" if held is None else "same" if held else "changed"


def _unlabel(gh, n, label: str) -> bool:
    """Take `label` off PR n: `gh pr edit --remove-label`, then the REST issues endpoint (the path _label's fallback
    takes; `pr edit` fails on the runner)."""
    if _ok(gh("pr", "edit", str(n), "--remove-label", label)):
        return True
    return _ok(gh("api", "--method", "DELETE", f"repos/{{owner}}/{{repo}}/issues/{n}/labels/{label}"))


def _timeout_close(gh, n, head, reason: str, text: str, dry_run: bool = False, *, label: str | None = None,
                   still=None, still_fields: str = "") -> str:
    """Jr's close of its own PR as a TIMEOUT, never a veto (jr/pending_prs.py coordinator_timeout): "closed" (in a dry
    run: would close), "kept" or "unreadable". The PR is read again first (`_recheck`, with `label` when the kind
    needs one): one that changed since the listing is kept and nothing is posted. Then the jr-timeout label, then the
    coordinator marker with `reason` and `text`, each step checked (no label or no marker, no close: a close then
    would read as a person's veto), then a last read right before `pr close` that also re-checks the reason
    (`still(doc)` on the fields `still_fields` adds: the same required check still red, the same BLOCK still the
    newest verdict). GitHub's close cannot be made conditional on a head, so a PR that changed by that last read is
    not closed and its label comes off again: while a PR is open the label and marker hold and veto nothing
    (pending_prs reads coordinator_timeout on closed PRs only), but left on, a person's later close would read as
    Jr's timeout. The marker comment stays. A `pr close` that fails is read once more: still open, its label comes off
    the same way ("unreadable"); closed after all, it is "closed". A label that will not come off, or a read that
    fails, is "unreadable". Left open: a push in the second between the last read and `pr close` is closed as this
    timeout, which a person can reopen."""
    fields = RECHECK_FIELDS + (",labels" if label else "")
    first = _recheck(gh, n, head, fields, label)
    if first != "same":
        return "kept" if first == "changed" else "unreadable"
    if dry_run:
        return "closed"
    if not _label(gh, n, kinds.TIMEOUT_LABEL):
        return "unreadable"
    if not _ok(gh("pr", "comment", str(n), "--body", f"{kinds.TIMEOUT_MARKER}\n{reason}\n{text}")):
        return "unreadable"
    last = _recheck(gh, n, head, fields + still_fields, label, still)
    if last != "same":
        unlabelled = _unlabel(gh, n, kinds.TIMEOUT_LABEL)
        return "kept" if last == "changed" and unlabelled else "unreadable"
    if _ok(gh("pr", "close", str(n))):
        return "closed"
    after = ci_watch._json(gh, "pr", "view", str(n), "--json", RECHECK_FIELDS)
    state = after.get("state") if isinstance(after, dict) else None
    if state == "CLOSED":
        return "closed"                       # the close went through although gh reported an error
    if state == "OPEN":
        _unlabel(gh, n, kinds.TIMEOUT_LABEL)  # still open: a person's later close must stay a veto
    return "unreadable"


def _fetch_branch(branch: str) -> None:
    import subprocess
    for ref in ("main", branch):
        p = subprocess.run(["git", "-C", str(REPO), "fetch", "-q", "origin", f"+refs/heads/{ref}:refs/remotes/origin/{ref}"],
                           capture_output=True, text=True, timeout=300)
        if p.returncode != 0:
            raise RuntimeError(f"git fetch {ref}: {p.stderr.strip()[:200]}")


def _guard(repo, *, base, head, branch):
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    import receipt_guard
    return receipt_guard.check(repo, base=base, head=head, branch=branch)


STATUS_RED = ("FAILURE", "ERROR")     # a commit status (StatusContext) that failed: `state`, it has no `conclusion`
# The GitHub Actions app. Measured 2026-12-13: every check main requires (branch protection's checks[].app_id and the
# ruleset's integration_id) is pinned to it.
ACTIONS_APP_ID = 15368


def _is_red(c: dict) -> bool:
    return (str(c.get("conclusion") or "").upper() == ci_watch.FAILURE
            or (bool(c.get("context")) and str(c.get("state") or "").upper() in STATUS_RED))


def _has_failure(pr: dict) -> bool:
    return any(_is_red(c) for c in pr.get("statusCheckRollup") or [] if isinstance(c, dict))


def _expiry_red(pr: dict, required: dict) -> list[tuple[str, str]]:
    """(check, where) of every REQUIRED check red at the PR's head, for the expiry only: a check run whose conclusion
    is FAILURE (by `name`) or a commit status whose `state` is FAILURE or ERROR (by `context`), counted by the app its
    requirement is pinned to (`required`: {context: app id or None}, `_main_required`). Unpinned: any check run or
    status by that name. Pinned to the Actions app: only an Actions run (a check run whose detailsUrl is an Actions
    job and that belongs to a workflow); a status never. Pinned to any other app: nothing, since nothing here proves
    which app made a check, so the PR is kept. `_red_required` and its callers (red_prs, canary_retry) still read
    check runs only: a status has no job to rerun or heal."""
    out = []
    for c in pr.get("statusCheckRollup") or []:
        if not isinstance(c, dict) or not _is_red(c):
            continue
        is_status = bool(c.get("context")) or c.get("__typename") == "StatusContext"
        name = c.get("context") if is_status else c.get("name")
        if name not in required:
            continue
        pin, m = required[name], ci_watch._RUN_JOB.search(str(c.get("detailsUrl") or ""))
        actions_run = not is_status and bool(m) and bool(c.get("workflowName"))
        if pin is None or (pin == ACTIONS_APP_ID and actions_run):
            out.append((name, f"run {m.group(1)}" if m else
                        f"status {str(c.get('state') or '').upper()}" if is_status else "check run FAILURE"))
    return out


def _pin(app) -> int | None:
    """An app id as GitHub's rules give it: None (or -1, "any app") is unpinned."""
    try:
        return None if app is None or int(app) == -1 else int(app)
    except (TypeError, ValueError):
        return None


def _add_pin(pins: dict, context: str, app) -> None:
    """A check two rules name keeps the looser pin (none, then the Actions app, then another app): a red check that
    breaks either rule blocks the merge."""
    rank = lambda p: 0 if p is None else 1 if p == ACTIONS_APP_ID else 2      # noqa: E731
    new = _pin(app)
    if context not in pins or rank(new) < rank(pins[context]):
        pins[context] = new


def _checks_pins(data) -> dict | None:
    """{context: app id} of a `required_status_checks` that lists `checks` (with `app_id`); None when it lists none."""
    checks = data.get("checks") if isinstance(data, dict) else None
    if not isinstance(checks, list) or not checks:
        return None
    pins: dict = {}
    for c in checks:
        if isinstance(c, dict) and c.get("context"):
            _add_pin(pins, str(c["context"]), c.get("app_id"))
    return pins


def _api_read(gh, path: str):
    """(doc, None) of a read, or (None, the HTTP status gh names on a failure, or None)."""
    p = gh("api", path)
    if getattr(p, "returncode", 1) == 0:
        try:
            return json.loads(p.stdout or "null"), None
        except ValueError:
            return None, None
    m = re.search(r"HTTP (\d{3})", str(getattr(p, "stderr", "") or ""))
    return None, int(m.group(1)) if m else None


def _classic_pins(gh, slug: str) -> dict | None:
    """{context: app id or None} of branch protection's required checks; {} when it requires none; None when it
    cannot be read. The branch summary first (any token that reads the repo): its `checks` carry the app ids. When it
    gives contexts without `checks`, or nothing, the protection endpoint (as ci_watch.required_checks falls back) has
    them; that endpoint needs admin rights, and its 404 or 403 leaves the summary's contexts unpinned. Any other
    failure, or an unreadable summary with no endpoint answer, is None."""
    branch = ci_watch._json(gh, "api", f"repos/{slug}/branches/main")
    protection = branch.get("protection") if isinstance(branch, dict) else None
    rsc = protection.get("required_status_checks") if isinstance(protection, dict) else None
    pins = _checks_pins(rsc)
    if pins is not None:
        return pins
    doc, status = _api_read(gh, f"repos/{slug}/branches/main/protection/required_status_checks")
    if isinstance(doc, dict):
        return _checks_pins(doc) or {c: None for c in ci_watch._contexts(doc) or []}
    if isinstance(branch, dict) and status in (403, 404):
        return {c: None for c in ci_watch._contexts(rsc) or []}
    return None


def _main_required(gh, slug: str | None) -> dict | None:
    """{context: app id or None} of every check main requires, with the app each is pinned to: branch protection's
    (the branch read as ci_watch.required_checks does, then the protection endpoint; `checks[].app_id`) and the
    rulesets' (`rules/branches/main`, `integration_id`; measured 2026-12-13: ledger-guard, g2-guard and jr-pr-guard
    are required by a ruleset only, so #2730's red ledger-guard was invisible to branch protection's list). The rules
    are read whole (`--paginate`, 100 a page). An empty list that was read is a list ({}: the rulesets' pins alone);
    None when either cannot be read."""
    if not slug:
        return None
    classic = _classic_pins(gh, slug)
    rules = ci_watch._json(gh, "api", f"repos/{slug}/rules/branches/main?per_page=100", "--paginate")
    if classic is None or not isinstance(rules, list):
        return None
    pins = dict(classic)
    for r in rules:
        if isinstance(r, dict) and r.get("type") == "required_status_checks":
            for c in (r.get("parameters") or {}).get("required_status_checks") or []:
                if isinstance(c, dict) and c.get("context"):
                    _add_pin(pins, str(c["context"]), c.get("integration_id"))
    return pins


def expire_tick_prs(gh, prs: list, now: str, dry_run: bool, guard=None, fetch=None, slug: str | None = None) -> dict:
    """Close the review-routed tick PRs older than EXPIRE_HOURS that the canary can never merge: a REQUIRED check
    red at the head (`_expiry_red`: a failed check run or commit status; `_main_required`: branch protection and
    rulesets, read once a call and only when a PR shows a failure), or the receipt guard still cannot vouch for it.
    At most EXPIRE_PER_TICK tick closes a tick (its own cap: expire_heal_prs has another), oldest first. Every expired
    PR is judged until that many are closed: an unreadable or eligible oldest one never keeps the younger ones open.
    An unreadable required-check list never closes or keeps a PR the guard vouches for (it is `unreadable`); a guard
    problem closes the PR whatever that list says. The close goes through `_timeout_close`, which reads the PR again
    before the label and after the marker: a PR whose head moved from the listed one (the head the red check was read
    at), or that is no longer open, ready and based on main, is kept. {"closed", "kept" (eligible, or changed since
    the listing), "unreadable"}."""
    guard, fetch = guard or _guard, fetch or _fetch_branch
    out = {"closed": [], "kept": [], "unreadable": []}
    required, read_required = None, False
    old = sorted((p for p in prs if kinds.kind_of(str(p.get("headRefName") or "")) == "tick"
                  and kinds.REVIEW_LABEL in _labels(p) and not p.get("isDraft") and not p.get("isCrossRepository")
                  and p.get("baseRefName") == "main" and _hours_since(p.get("createdAt"), now) >= EXPIRE_HOURS),
                 key=lambda p: (str(p.get("createdAt") or ""), p["number"]))
    for p in old:
        if len(out["closed"]) >= EXPIRE_PER_TICK:
            break
        n, branch = p["number"], p["headRefName"]
        failed = _has_failure(p)
        if failed and not read_required:
            required, read_required = _main_required(gh, slug), True
        red = _expiry_red(p, required) if failed and required else []
        if red:
            why = "\n".join(f"- required check `{check}` failed at the head ({where})" for check, where in red[:8])
            text = EXPIRED_RED.format(hours=EXPIRE_HOURS, why=why, days=pending_prs.EXPIRED_HOLD_DAYS)
        else:
            try:
                fetch(branch)
                problems, _ = guard(REPO, base="origin/main", head=f"origin/{branch}", branch=branch)
            except Exception:  # noqa: BLE001 — git or an upstream unreadable: never close on a guess
                out["unreadable"].append(n)
                continue
            if not problems:
                # a failure main's required list cannot place (unreadable): neither eligible nor red, judged next tick
                out["unreadable" if failed and required is None else "kept"].append(n)
                continue
            why = "\n".join(f"- {x}" for x in problems[:8])
            text = EXPIRED.format(hours=EXPIRE_HOURS, why=why, days=pending_prs.EXPIRED_HOLD_DAYS)
        # the last read re-checks the reason: the same required check still red at that head (a guard close stands
        # on the guard's own reasons); "unreadable": no label or marker (no timeout), or still open: judged next tick
        still = None
        if red:
            def still(d, names=frozenset(c for c, _ in red)):
                return bool(names & {c for c, _ in _expiry_red(d, required)})
        out[_timeout_close(gh, n, p.get("headRefOid"), pending_prs.EXPIRED_REASON, text, dry_run,
                           label=kinds.REVIEW_LABEL, still=still,
                           still_fields=",statusCheckRollup" if red else "")].append(n)
    return out


def expire_heal_prs(gh, slug: str, prs: list, now: str, dry_run: bool) -> dict:
    """Close Jr's own heal PRs (kind `heal`: same repository, based on main, not draft) open HEAL_EXPIRE_HOURS whose
    newest trusted agent-review verdict at their CURRENT head is BLOCK, as a timeout through `_timeout_close`: at most
    EXPIRE_PER_TICK heal closes a tick (its own cap, beside expire_tick_prs's), oldest first. A PASS at the head waits
    for the code canary; no trusted verdict at the head (a fix pushed and not judged yet, a BLOCK of an older head
    only, the review lane down) waits for the review. The close goes through `_timeout_close`, which reads the PR
    again before the label and after the marker: a head that moved since the listing, or a PR no longer open, ready
    and based on main, waits too. Comments or a re-read that cannot be read close nothing. {"closed", "kept" (PASS,
    no verdict, or changed since the listing), "unreadable"}."""
    out = {"closed": [], "kept": [], "unreadable": []}
    old = sorted((p for p in prs if kinds.kind_of(str(p.get("headRefName") or "")) == "heal" and p.get("headRefOid")
                  and not p.get("isDraft") and not p.get("isCrossRepository") and p.get("baseRefName") == "main"
                  and _hours_since(p.get("createdAt"), now) >= HEAL_EXPIRE_HOURS),
                 key=lambda p: (str(p.get("createdAt") or ""), p["number"]))
    for p in old:
        if len(out["closed"]) >= EXPIRE_PER_TICK:
            break
        n, head = p["number"], p["headRefOid"]
        comments = ci_watch._json(gh, "api", f"repos/{slug}/issues/{n}/comments", "--paginate")
        if not isinstance(comments, list):
            out["unreadable"].append(n)       # no verdict could be read: never close on a guess
            continue
        v = agent_review.verdict_for_head(comments, head)
        if not v or v["verdict"] != "BLOCK":
            out["kept"].append(n)
            continue
        def still(_d, n=n, head=head):
            # the last read re-checks the verdict: a newer PASS at the same head keeps the PR for the code canary
            again = ci_watch._json(gh, "api", f"repos/{slug}/issues/{n}/comments", "--paginate")
            if not isinstance(again, list):
                return None
            now_v = agent_review.verdict_for_head(again, head)
            return bool(now_v and now_v["verdict"] == "BLOCK")
        out[_timeout_close(gh, n, head, pending_prs.EXPIRED_REASON,
                           HEAL_EXPIRED.format(hours=HEAL_EXPIRE_HOURS, verdict=f"BLOCK at {head[:8]}"), dry_run,
                           still=still)].append(n)
    return out


def review_lane_warning(now: str, state_path: Path | None = None) -> str | None:
    """One line for the tick when the backup reviewer was asked today and answered nothing (the runner's
    reviewer keeps that in its own state file on the same machine). Silence used to be the only sign."""
    try:
        state = agent_review.load_state(state_path or agent_review.DEFAULT_STATE)
    except Exception:  # noqa: BLE001
        return None
    empty = state.get("fallback_empty") or {}
    if empty.get("day") != ci_watch._utc_day(now) or not empty.get("prs"):
        return None
    prs = ", ".join(f"#{n}" for n in empty["prs"][:5])
    return (f"the backup reviewer was asked and gave NO verdict today ({prs}): the subscription lane is down "
            "and the API lane is not answering (check the API account's credit and the agent-review runs)")


def _behind_main(gh, slug: str, head: str) -> bool:
    """main has commits the PR head lacks (compare head...main: ahead_by > 0). Unreadable → False: never
    merge into a PR on a guess."""
    cmp = ci_watch._json(gh, "api", f"repos/{slug}/compare/{head}...main")
    return isinstance(cmp, dict) and int(cmp.get("ahead_by") or 0) > 0


def _comments(gh, slug: str, number: int) -> list:
    return ci_watch._json(gh, "api", f"repos/{slug}/issues/{number}/comments", "--paginate") or []


def plan(gh, slug: str, prs: list) -> list[ci_watch.Verdict]:
    """The chore incidents the open PRs call for now."""
    out = []
    for pr in prs:
        if not _eligible(pr):
            continue
        n, branch, head = pr["number"], pr["headRefName"], pr["headRefOid"]
        # a demand PR's conflict is never heal work: the heal relay may not touch docs/demand/, so a dispatched
        # job can only fail (2ebbc311 on #2057: two dispatches, then "gave up"). Its owner is the demand runner,
        # which closes a superseded snapshot (demand_run._close_superseded) and republishes the next day.
        if pr.get("mergeStateStatus") == "DIRTY" and not branch.startswith(DEMAND_PREFIX):
            out.append(ci_watch.pr_fix_verdict("conflict", n, branch, head))
        if HUMAN_LABEL in _labels(pr):
            v = agent_review.verdict_for_head(_comments(gh, slug, n), head)
            if v and v["verdict"] == "BLOCK":
                out.append(ci_watch.pr_fix_verdict("review-fix", n, branch, head,
                                                   {"findings": list(v.get("findings") or [])}))
    return out


def _closed(gh, store: ci_watch.Store, open_numbers: set) -> dict:
    """{number: MERGED|CLOSED} for the PRs behind live chore incidents that are no longer open."""
    out = {}
    for rec in store._load()["incidents"].values():
        n = ((rec["context"].get("evidence") or {}).get("pr"))
        if not ci_watch.is_pr_fix(rec) or rec["state"] not in ci_watch.LIVE or n in open_numbers or n in out:
            continue
        st = (ci_watch._json(gh, "pr", "view", str(n), "--json", "state") or {}).get("state")
        if st in ("MERGED", "CLOSED"):
            out[n] = st
    return out


def _hours_since(stamp: str | None, now: str) -> float:
    return ci_watch._hours(str(stamp or "").replace("Z", "+00:00") or None, now)


SELF_SUFFICIENT_DAYS = 7
# The catalog's daily size, one row a day from the tick (jr/data_snapshot.py, SPEC-data-trend.md).
TREND = REPO / "docs" / "telemetry" / "data-trend.jsonl"
GROWTH_COUNTS = ("firmware_count", "recipe_count", "boards_with_firmware", "boards_zero_firmware")
SCOREBOARD_KEEP = 60


JR_BRANCHES = (kinds.TICK_PREFIX, kinds.RESEARCH_PREFIX, kinds.HEAL_PREFIX)


def _jr_authored(branch) -> bool:
    """A PR Jr itself opened: a tick, a demand work item, a heal. Everything else is a person's."""
    return str(branch or "").startswith(JR_BRANCHES)


def _machine(login: str | None) -> bool:
    """A merge Jr or a workflow made (a canary's `gh pr merge --auto` shows its token's account)."""
    login = str(login or "")
    return login == publish.JR_LOGIN or login.endswith("[bot]") or login.startswith("app/")


def catalog_growth(day: str, path: Path | None = None) -> tuple[int | None, str]:
    """(growth, span) of the catalog between the trend row of `day` and the newest row before it: firmware,
    recipes, boards (with and without firmware) and filled board fields (`board_fields[*].count`), so a new
    record, a new recipe or a backfilled field all count. (None, why) when the file cannot be read, has no row
    for `day`, or has nothing before it. The newest row per date wins (a re-run appends)."""
    try:
        lines = (path or TREND).read_text(encoding="utf-8").splitlines()
        rows = {}
        for line in lines:
            if line.strip():
                row = json.loads(line)
                if isinstance(row, dict) and row.get("date"):
                    rows[str(row["date"])] = row
    except (OSError, ValueError) as e:
        return None, f"catalog growth unreadable ({e.__class__.__name__})"
    if day not in rows:
        return None, f"catalog growth unknown: no trend row for {day}"
    before = sorted(d for d in rows if d < day)
    if not before:
        return None, "catalog growth unknown: fewer than two trend rows"

    def size(row: dict) -> int:
        fields = row.get("board_fields") or {}
        return (sum(int(row.get(k) or 0) for k in GROWTH_COUNTS)
                + sum(int((v or {}).get("count") or 0) for v in fields.values() if isinstance(v, dict)))
    return size(rows[day]) - size(rows[before[-1]]), f"{before[-1]}→{day}"


def _expiry_finishes(gh, slug: str | None, pr: dict) -> bool:
    """A Jr heal PR that expire_heal_prs closes by itself (ready, same repository, based on main) whose newest trusted
    verdict at its current head is BLOCK, read as plan() and expire_heal_prs read it. Its needs-human label is what
    plan() opens review-fix on, so it stays; the PR is Jr's to finish, not a person's. A PASS with the label (a
    human-only path), no verdict at the head, or comments that cannot be read (no verdict) is not."""
    head = pr.get("headRefOid")
    if (not slug or not head or kinds.kind_of(str(pr.get("headRefName") or "")) != "heal" or pr.get("isDraft")
            or pr.get("isCrossRepository") or pr.get("baseRefName") != "main"):
        return False
    v = agent_review.verdict_for_head(_comments(gh, slug, pr["number"]), head)
    return bool(v and v["verdict"] == "BLOCK")


def daily(gh, store: ci_watch.Store, prs: list, now: str, slug: str | None = None) -> str | None:
    """Once a UTC day from DIGEST_HOUR: the owner's audit and the self-sufficiency scoreboard in one line.
    The scoreboard measures JR, not people: a day is self-sufficient when no person had to merge one of Jr's
    own PRs (`jr/tick-*`, `jr/research-*`, `jr/heal-*`) in the last 24 h, none of Jr's own PRs carries
    `needs-human` (except a heal PR BLOCKed at its head, which expire_heal_prs closes by itself: Jr's queue,
    2026-12-14), no heal incident is stuck (needs_human, stalled, halted), AND the catalog grew since the day
    before (`catalog_growth`: 2026-11-21, a day of 36 bookkeeping merges and nothing added is not Jr doing its
    job; unreadable growth proves nothing, so it is not self-sufficient either). People
    merging and holding their OWN PRs is ordinary work: counted and shown, never a broken day (2026-11-19:
    the first line read 0/7 for a person's 18 infrastructure merges and 6 PRs blocked by review; under that
    rule the count could never reach 7 while anybody worked here). Merges unreadable → not proven → not
    self-sufficient. The consecutive count is kept in the store; SELF_SUFFICIENT_DAYS in a row is the claim
    (SPEC-jr-self-heal.md §1d) and nothing less is."""
    when = datetime.fromisoformat(now)
    data = store._load()
    day = when.strftime("%Y-%m-%d")
    if when.hour < DIGEST_HOUR or data.get("digest_day") == day:
        return None
    since = (when - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    merged = ci_watch._json(gh, "pr", "list", "--state", "merged", "--limit", "200", "--search", f"merged:>={since}",
                            "--json", "number,headRefName,mergedBy")
    mine = [p for p in prs if _jr_authored(p.get("headRefName"))]
    theirs = [p for p in prs if not _jr_authored(p.get("headRefName")) and not p.get("isDraft")]
    labelled = [p for p in mine if HUMAN_LABEL in _labels(p)]
    # a heal PR BLOCKed at its head: Jr's review-fix gave up and expire_heal_prs closes it at HEAL_EXPIRE_HOURS, so no
    # person is in its path (measured 2026-12-14: #2767 was the day's only wait). Its label stays (plan() needs it).
    finishing = {p["number"] for p in labelled if _expiry_finishes(gh, slug, p)}
    waiting = [f"#{p['number']} needs-human {_hours_since(p.get('updatedAt'), now):.0f} h" for p in labelled
               if p["number"] not in finishing]
    # Jr's own open PRs without that label are Jr's QUEUE, not a wait on a person: an eligible tick PR waits for
    # the canary's next run, one the guard cannot vouch for (or red on a required check) is closed by expire_tick_prs
    # after EXPIRE_HOURS, a heal PR waits for the agent review (expire_heal_prs closes it after HEAL_EXPIRE_HOURS
    # when the review BLOCKed its head). Shown, never counted.
    queue = sorted((p for p in mine if not p.get("isDraft")
                    and (HUMAN_LABEL not in _labels(p) or p["number"] in finishing)),
                   key=lambda p: str(p.get("createdAt") or ""))
    stuck = [f"{r['id']} {r['state']}" for r in data["incidents"].values() if r["state"] in ("needs_human", "stalled")]
    if data.get("halted"):
        stuck.append("self-heal paused until 00:00 UTC")
    if merged is None:
        by_jr = by_person = own = None
        ok = False
    else:
        by_jr = sum(1 for m in merged if _machine((m.get("mergedBy") or {}).get("login")))
        by_hand = [m for m in merged if not _machine((m.get("mergedBy") or {}).get("login"))]
        by_person = sum(1 for m in by_hand if _jr_authored(m.get("headRefName")))    # a person did Jr's job
        own = len(by_hand) - by_person                                               # people's own work
        ok = by_person == 0 and not waiting and not stuck
    grew, span = catalog_growth(day)
    ok = bool(ok) and grew is not None and grew > 0
    rows = [r for r in (data.get("scoreboard") or []) if r.get("day") != day]
    blocked = sum(1 for p in theirs if HUMAN_LABEL in _labels(p))
    rows.append({"day": day, "by_jr": by_jr, "by_person": by_person, "waiting": len(waiting), "stuck": len(stuck),
                 "ok": ok, "own_merged": own, "own_open": len(theirs), "grew": grew})
    rows = rows[-SCOREBOARD_KEEP:]
    streak = 0
    for r in reversed(rows):
        if not r.get("ok"):
            break
        streak += 1
    data.update(digest_day=day, scoreboard=rows)
    store._save(data)
    merges = ("merges unreadable" if merged is None
              else f"merged by Jr {by_jr} · Jr's PRs merged by a person {by_person}")
    held = (("Jr needs a person: " + ", ".join(waiting + stuck)) if (waiting or stuck)
            else "nothing of Jr's waits on a person")
    people = f"people's own: {own if own is not None else '?'} merged, {len(theirs)} open ({blocked} blocked by review)"
    jrq = ("Jr's own queue: empty" if not queue else
           f"Jr's own queue: {len(queue)} open (oldest #{queue[0]['number']}, "
           f"{_hours_since(queue[0].get('createdAt'), now):.0f} h)"
           + "".join(f", #{p['number']} BLOCK (Jr closes it at {HEAL_EXPIRE_HOURS} h)" for p in queue
                     if p["number"] in finishing))
    verdict = (f"self-sufficient {min(streak, SELF_SUFFICIENT_DAYS)}/{SELF_SUFFICIENT_DAYS} days"
               + (" — SELF-SUFFICIENT" if streak >= SELF_SUFFICIENT_DAYS else ""))
    growth = (span if grew is None else f"catalog {grew:+d} ({span})" if grew else f"catalog did not grow ({span})")
    return f"🧹 Jr daily {day} (last 24 h): {merges} · {growth} · {held} · {jrq} · {people} · {lab_line()} · {jobs_line(when)} · {verdict}"


def jobs_line(now: datetime) -> str:
    """How many of Jr's runner jobs run as the unprivileged runner user (ops/runner/README.md): each of its units leaves
    `<job>.ran` in the shared receipts directory (JR_RUNNER_RECEIPTS). A scheduled job counts when its receipt is newer
    than its `fresh_hours`; the long-running lab service when its receipt says it is running. `?` when this host has no
    receipts directory. Never raises: a watch line is never lost to it."""
    try:
        jobs = json.loads((REPO / "ops" / "runner" / "jobs.json").read_text(encoding="utf-8"))["jobs"]
    except (OSError, ValueError, KeyError):
        return "jobs as jr: unavailable"
    where = os.environ.get("JR_RUNNER_RECEIPTS")
    if not where or not Path(where).is_dir():
        return f"jobs as jr: ?/{len(jobs)}"
    n = 0
    for j in jobs:
        p = Path(where) / f"{j['name']}.ran"
        try:
            if j.get("long_running"):
                n += p.read_text(encoding="utf-8").startswith("running ")
            else:
                n += now.timestamp() - p.stat().st_mtime <= float(j["fresh_hours"]) * 3600
        except (OSError, ValueError, KeyError):
            continue
    return f"jobs as jr: {n}/{len(jobs)}"


def lab_line() -> str:
    """The hardware lab's segment (jr/lab/status.py): its results on this checkout, its stranded boards from the
    runner's lab state (`?` when there is none here). Never raises: a watch line is never lost to it."""
    try:
        from lab import service, status
        state = service._load(Path(os.environ.get("JR_LAB_STATE") or service.DEFAULT_STATE)) or None
        return status.line(REPO, state)
    except Exception as e:  # noqa: BLE001
        return f"lab: unavailable ({type(e).__name__})"


def run(gh, store: ci_watch.Store, now: str, *, slug: str, dry_run: bool = False,
        autonomy_path: Path = ci_watch.AUTONOMY_PATH) -> dict:
    try:
        prs = list_settled(lambda: ci_watch._json(gh, "pr", "list", "--state", "open", "--limit", "200", "--json", PR_FIELDS),
                           lambda p: p.get("mergeStateStatus") == "UNKNOWN")
        if prs is None:
            return {"status": "unavailable", "why": "gh pr list failed"}
        wanted = plan(gh, slug, prs)
        reds = red_prs(gh, slug, prs, store, dry_run, now)
        wanted += reds["verdicts"]
        touched = {n for n, _ in reds["reruns"]} | {n for n, _ in reds["update_branch"]}
        rest = [p for p in prs if p.get("number") not in touched]
        if dry_run:
            retries = canary_retry(gh, slug, rest, store, now, True, autonomy_path=autonomy_path)
            expired = expire_tick_prs(gh, rest, now, True, slug=slug)
            healed = expire_heal_prs(gh, slug, rest, now, True)
            snaps = refresh_snapshots(gh, slug, rest, store, now, True)
            return {"status": "ok", "would": [f"record {v.check}" for v in wanted]
                    + [f"rerun #{n} run {r}" for n, r in reds["reruns"]]
                    + [f"merge main into #{n}" for n, _ in reds["update_branch"]]
                    + [f"canary retry #{n} (merge main)" for n, _ in retries["update_branch"]]
                    + [f"canary retry #{n} (rerun {r})" for n, r in retries["rerun"]]
                    + [f"close tick PR #{n} ({EXPIRE_HOURS} h, not eligible)" for n in expired["closed"]]
                    + [f"close heal PR #{n} ({HEAL_EXPIRE_HOURS} h, BLOCK at its head)" for n in healed["closed"]]
                    + [f"merge main into demand snapshot #{n}" for n in snaps], "digest": None}
        for _, run_id in reds["reruns"]:
            gh("run", "rerun", str(run_id), "--failed")
        for n, head in reds["update_branch"]:
            # REST, not `gh pr update-branch` (the runner's gh 2.46 has no such subcommand); expected_head_sha
            # makes GitHub refuse if the PR moved since we looked
            gh("api", "-X", "PUT", f"repos/{slug}/pulls/{n}/update-branch", "-f", f"expected_head_sha={head}")
        # after the actions red_prs already remembered: a budget that ends here must never cost them
        retries = canary_retry(gh, slug, rest, store, now, False, autonomy_path=autonomy_path)
        acted = {n for n, _ in retries["update_branch"] + retries["rerun"]}
        expired = expire_tick_prs(gh, [p for p in rest if p.get("number") not in acted], now, False, slug=slug)
        healed = expire_heal_prs(gh, slug, [p for p in rest if p.get("number") not in acted], now, False)
        snaps = refresh_snapshots(gh, slug, [p for p in rest if p.get("number") not in acted], store, now, False)
        recorded, gave_up_open = [], []
        for v in wanted:
            rec = store.record(v, now)
            if rec:
                recorded.append(rec["id"])
                if rec["state"] == "abandoned" and ci_watch.is_pr_fix(rec):
                    ev = rec["context"].get("evidence") or {}
                    if not _give_up_on_pr(gh, rec) and str(ev.get("pr_branch") or "").startswith(kinds.HEAL_PREFIX):
                        gave_up_open.append(ev.get("pr"))      # a heal PR whose label, marker or close failed
        progress = store.pr_fix_progress({p["number"]: p.get("headRefOid") for p in prs},
                                         {v.check for v in wanted if ci_watch.is_pr_fix(v.check)},
                                         _closed(gh, store, {p["number"] for p in prs}), now)
        progress["resolved"] += store.resolve_pr_red(reds["fingerprints"], now)
        lane = review_lane_warning(now)
        warnings = [lane] if lane else []
        if expired["closed"]:
            warnings.append("tick PR expiry closed " + ", ".join(f"#{n}" for n in expired["closed"])
                            + f" ({EXPIRE_HOURS} h, not eligible: a 7-day hold, not a veto)")
        if gave_up_open:
            warnings.append("heal: gave up on " + ", ".join(f"#{n}" for n in gave_up_open)
                            + " but the PR is still open (the label, the marker or the close failed; nobody retries"
                            + f" it for {ci_watch.ABANDON_DAYS} days)")
        if expired["unreadable"]:
            warnings.append("tick PR expiry could not close " + ", ".join(f"#{n}" for n in expired["unreadable"])
                            + " (git, the guard, the required checks, the label, the marker or the close failed; the next"
                            + " tick tries again)")
        if healed["closed"]:
            warnings.append("heal PR expiry closed " + ", ".join(f"#{n}" for n in healed["closed"])
                            + f" ({HEAL_EXPIRE_HOURS} h, BLOCK at its head: a timeout, not a veto)")
        if healed["unreadable"]:
            warnings.append("heal PR expiry could not close " + ", ".join(f"#{n}" for n in healed["unreadable"])
                            + " (the comments, the label, the marker or the close failed; the next tick tries again)")
        return {"status": "ok", "recorded": recorded, "labels_created": ensure_labels(gh, store, now),
                "warnings": warnings,
                "reruns": [n for n, _ in reds["reruns"]],
                "canary_retries": [n for n, _ in retries["update_branch"] + retries["rerun"]],
                "canary_retry_failed": retries["failed"],
                "expired": expired["closed"], "expire_unreadable": expired["unreadable"],
                "heal_expired": healed["closed"], "heal_expire_unreadable": healed["unreadable"],
                "updated": [n for n, _ in reds["update_branch"]] + snaps, "resolved": progress["resolved"], "pushed": progress["pushed"],
                "stalled": progress["stalled"], "nudges": store.nudges(), "digest": daily(gh, store, prs, now, slug=slug)}
    except Exception as e:      # noqa: BLE001 — the tick must keep running whatever happens here
        return {"status": "unavailable", "why": f"{type(e).__name__}: {e}"[:300]}
