"""EspAtlas Jr — the demand-work relay (jr/relay.py; replaces the runner's agent-prompt EXECUTOR RELAY v5).

The coding delegate (launched by the operator's jr-daily launcher) commits a work item on its local branch
`jr/research-<key>` and stops: it cannot push or open pull requests. This relay pushes each such branch and
opens its ONE draft PR, deterministically, with every rule read from the repo — the work-key shape
(research_work.KEY_RE), the class of the work (research_work.class_of), the PR titles of
docs/demand/EXECUTOR-PROMPT.md, and the human-only list (scripts/code_canary.HUMAN_ONLY). It never merges.

Per branch, binding everything to ONE commit (TIP), exactly as RELAY v5 did, plus a path allowlist v5 lacked:
  R1 the key is one the broker mints and the branch is jr/research-<key>; no PR exists for the branch (any state),
     except the one case R6 finishes: a single open DRAFT PR of a resolver branch, which is marked ready;
  R2 `git merge-base --all origin/main TIP` is exactly one sha; a remote branch, if any, is an ancestor of TIP;
  R3 the paths TIP changes (against that merge base) fit the work class: resolver = jr/** + docs/demand/
     (never a human-only path); hygiene = the quoted record + docs/demand/; dead_source = the record whose cited url
     died (modified) + docs/demand/; settle = docs/demand/ only; a
     board (search/pam) = added data/boards/**/board.md + docs/demand/; every class but settle changes more than
     docs/demand/ and its queue candidate at TIP is validated (work_record.link's own gate, which R7 runs); and the
     demand guard's own R6 (scripts/demand_guard.py) holds from that merge base to TIP: every commit that touches
     docs/demand/ has a `chore(demand):` subject, a clean merge of main not counted, and (the executor prompt's rule,
     which R6 does not check) no commit but a merge that touches docs/demand/ changes anything else. A PR the guard must
     refuse is never opened: no machine path closes one (2026-12-19: #2980 carried its validate write inside its
     fix(catalog) commit);
  R4 in a throwaway worktree at TIP, with no tokens in the environment: scripts/validate.py and
     `jr/work_record.py check` pass;
  R5 push TIP (never --force, never main) and `git ls-remote` equals TIP;
  R6 open ONE PR labelled jr-review whose body names TIP; title per class; a resolver PR opens ready (the agent
     reviewer never looks at drafts), the others as drafts. When the delegate already opened the branch's PR as a
     draft and it is a resolver branch, `gh pr ready` it (2026-12-07; #2539 waited 17 h as a draft);
  R7 when the receipt has no pr_url: `work_record.py link` in the same worktree, commit, re-check, push TIP2,
     ls-remote equals TIP2, update the local branch.
  R8 when TIP conflicts with origin/main ONLY in the demand pair (the second item of a day, after the first merged:
     GitHub runs no pull_request workflow on a conflicted PR, 2026-12-07 #2581), main's `work_record.py refresh`
     transplants the branch's own receipt and candidate onto main's pair as a merge commit (TIP2, never --force);
     R2-R7 then hold for TIP2. A conflict in any other path defers to a person. An OPEN PR already on the branch
     (any class, draft or ready) is refreshed the same way when the remote branch equals TIP (2026-12-15: #2819,
     #2821 and #2854 opened before the day's first item merged, then conflicted in the pair and waited), or is TIP
     plus clean merges of main and nothing else, the shape GitHub's update-branch writes: each added commit has two
     parents, the first the commit before it (TIP at the end of the chain), the second on origin/main's first-parent
     chain, and a tree equal to the clean merge of the two. That proves what R8 needs, that every byte it starts
     from is TIP's or main's; it does not prove GitHub wrote the merge (git keeps no record of which commits were
     main's tip), and need not (2026-12-19: Jr's chores retry brought #2920 up to date, the next demand merge
     conflicted its pair, and with the remote no longer TIP nothing could refresh it).
A failure skips that key with its reason (RELAY DEFER); nothing is pushed for it.

    python3 jr/relay.py --clone <exec clone> [--dry-run]      # one JSON line per key, then a summary line
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "jr"), str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]

import research_work as rw  # noqa: E402

LABEL = "jr-review"
DEMAND_DIR = "docs/demand/"
RECEIPTS = "docs/demand/work-receipts.json"
QUEUE = "docs/demand/research-queue.json"
SETTLE_STATES = ("abandoned", "rejected")


class Defer(Exception):
    """This key is not relayed today; the message is the reason."""


def _git(clone: Path, *args: str, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=clone, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise Defer(f"git {' '.join(args[:3])} failed: {(p.stderr or p.stdout).strip()[:200]}")
    return p.stdout.strip()


def default_gh(*args: str) -> str:
    p = subprocess.run(["gh", *args], capture_output=True, text=True)
    if p.returncode != 0:
        raise Defer(f"gh {' '.join(args[:2])} failed: {(p.stderr or p.stdout).strip()[:200]}")
    return p.stdout.strip()


def _receipt(clone: Path, tip: str, key: str) -> dict:
    try:
        doc = json.loads(_git(clone, "show", f"{tip}:{RECEIPTS}"))
    except ValueError as e:
        raise Defer(f"receipts unreadable at {tip[:8]}: {e}") from e
    rows = [r for r in doc.get("receipts") or [] if isinstance(r, dict) and r.get("key") == key]
    if len(rows) != 1:
        raise Defer(f"{len(rows)} receipts for {key} at {tip[:8]}, expected 1")
    return rows[0]


def _require_validated(clone: Path, tip: str, key: str) -> None:
    """The queue candidate at TIP passes work_record.link's own gate (validated or linked, with a readable
    validation). Review BLOCK 2 of #2213: the receipt's phase is no gate, it reads 'author' only after link (R7)."""
    try:
        found = [c for c in json.loads(_git(clone, "show", f"{tip}:{QUEUE}"))["candidates"].values()
                 if isinstance(c, dict) and rw.candidate_key(c) == key]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise Defer(f"queue unreadable at {tip[:8]}: {e}") from e
    if len(found) != 1:
        raise Defer(f"{len(found)} queue candidates for {key} at {tip[:8]}, expected 1")
    status = found[0].get("status")
    if status not in (rw.STATUS_VALIDATED, rw.STATUS_LINKED) or rw.readable_validation(found[0]) is None:
        raise Defer(f"the work item is not validated at TIP (queue candidate {status!r}, "
                    f"readable validation: {rw.readable_validation(found[0]) is not None})")


def work_class(receipt: dict) -> str:
    """settle | resolver | hygiene | dead_source | board — the shape of the branch's change."""
    if receipt.get("state") in SETTLE_STATES:
        return "settle"
    c = rw.class_of(receipt.get("source"))
    return {rw.CLASS_RESOLVER: "resolver", rw.CLASS_HYGIENE: "hygiene",
            rw.CLASS_DEAD_SOURCE: "dead_source"}.get(c, "board")


def commit_problems(clone: Path, base: str, tip: str) -> list[str]:
    """R3's commit rule: the demand guard's R6 (scripts/demand_guard.py, this relay's own code, never the branch's),
    run over base..TIP as the demand-guard job will run it on the PR; [] when it holds."""
    import demand_guard
    problems: list[str] = []
    try:
        demand_guard._check_commits(clone, base, tip, problems, [])
    except demand_guard.Unreadable as e:
        problems.append(f"R6 unreadable: {e}")
    return problems + mixed_demand_commits(clone, base, tip)


def mixed_demand_commits(clone: Path, base: str, tip: str) -> list[str]:
    """R3's commit shape, the executor prompt's rule the guard's R6 (subject only) does not check: a commit that
    touches docs/demand/ holds nothing else; a merge is judged by R6 alone. [] when it holds."""
    mixed = []
    for row in _git(clone, "log", "--no-merges", "--format=%H%x1f%s", f"{base}..{tip}", "--", "docs/demand").splitlines():
        sha, subject = row.split("\x1f", 1)
        paths = _git(clone, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).splitlines()
        if any(p and not p.startswith("docs/demand/") for p in paths):
            mixed.append(subject)
    return [f"commit(s) touching docs/demand/ that also change other paths: {mixed[:3]}"] if mixed else []


def path_problems(kind: str, changes: list[tuple[str, str]], receipt: dict) -> list[str]:
    """R3: the changed (status, path) pairs outside the class's allowlist; [] when the change fits."""
    import code_canary
    bad = []
    record = (((receipt.get("quote") or {}).get("record") or "") if kind == "hygiene"
              else ((receipt.get("dead_source") or {}).get("record") or "") if kind == "dead_source" else "")
    for status, path in changes:
        if code_canary.is_human_only(path):
            bad.append(f"human-only path {path}")
        elif path.startswith(DEMAND_DIR):
            continue
        elif kind == "resolver" and path.startswith("jr/"):
            continue
        elif kind in ("hygiene", "dead_source") and record and path == record and status == "M":
            continue
        elif kind == "board" and status == "A" and path.startswith("data/boards/") and path.endswith("/board.md"):
            continue
        else:
            bad.append(f"{status} {path} is outside the {kind} work shape")
    if kind != "settle" and not any(p.startswith(DEMAND_DIR) for _, p in changes):
        bad.append("no docs/demand/ change: the work item was not recorded")
    # Review BLOCK of #2213: a branch holding only the step-1 `attempt` bookkeeping is work never done; relaying
    # it opened a PR that then blocked the item forever. Work classes must change something besides docs/demand/.
    if kind != "settle" and not any(not p.startswith(DEMAND_DIR) for _, p in changes):
        bad.append(f"only docs/demand/ changed: no {kind} work on the branch")
    if kind == "settle" and not changes:
        bad.append("nothing changed")
    return bad


def title_for(kind: str, key: str, receipt: dict, board_name: str | None = None) -> str:
    """The PR title docs/demand/EXECUTOR-PROMPT.md names for each class."""
    if kind == "settle":
        return f"chore(demand): settle {key} {receipt.get('state')}"
    if kind == "resolver":
        prov = receipt.get("resolver") or {}
        return f"feat(jr): {prov.get('vendor')} {prov.get('field')} extractor (demand work {key})"
    if kind == "hygiene":
        return f"fix(catalog): {(receipt.get('quote') or {}).get('id')} quotes (demand work {key})"
    if kind == "dead_source":
        return f"fix(catalog): {(receipt.get('dead_source') or {}).get('id')} dead sources (demand work {key})"
    if not board_name:
        raise Defer("board branch: no added board.md with a name")
    return f"feat(catalog): {board_name} (demand work {key})"


def _board_name(clone: Path, tip: str, changes: list[tuple[str, str]]) -> str | None:
    import yaml
    for status, path in changes:
        if status == "A" and path.startswith("data/boards/") and path.endswith("/board.md"):
            text = _git(clone, "show", f"{tip}:{path}")
            parts = text.split("---")
            fm = yaml.safe_load(parts[1]) if len(parts) > 2 else None
            if isinstance(fm, dict) and fm.get("name"):
                return str(fm["name"])
    return None


def _sandboxed_checks(worktree: Path, today: str) -> None:
    """R4: the catalog validator and the work-record check at TIP, with no GitHub token in the environment."""
    with tempfile.TemporaryDirectory() as home:
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home}
        for cmd in ([sys.executable, "scripts/validate.py"],
                    [sys.executable, "jr/work_record.py", "check", "--date", today]):
            p = subprocess.run(cmd, cwd=worktree, env=env, capture_output=True, text=True)
            if p.returncode != 0:
                line = ((p.stdout or "") + (p.stderr or "")).strip().splitlines()[-1:] or ["(no output)"]
                raise Defer(f"{' '.join(cmd[1:3])} failed at TIP: {line[0][:200]}")


def _link(worktree: Path, key: str, url: str, today: str) -> None:
    """R7's write: the one write path into the queue/receipts pair (CLAUDE.md). Review BLOCK 3 of #2213: it runs
    THIS relay's work_record.py (main's code) against the TIP worktree's docs/demand, never the branch's own copy,
    and with no token in the environment and a throwaway HOME, so nothing the delegate wrote runs with the relay's
    credentials."""
    with tempfile.TemporaryDirectory() as home:
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home}
        p = subprocess.run([sys.executable, str(REPO / "jr" / "work_record.py"), "--demand-dir",
                            str(worktree / "docs" / "demand"), "--date", today, "link", key, url],
                           cwd=worktree, env=env, capture_output=True, text=True)
    if p.returncode != 0:
        raise Defer(f"work_record.py link refused: {(p.stderr or p.stdout).strip()[:200]}")


def _pair_conflict(clone: Path, tip: str) -> bool:
    """R8: False when TIP merges clean onto origin/main; True when only the demand pair conflicts; Defer otherwise."""
    p = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only", "--no-messages", "origin/main", tip],
                       cwd=clone, capture_output=True, text=True)
    if p.returncode == 0:
        return False
    if p.returncode != 1:
        raise Defer(f"git merge-tree failed: {(p.stderr or p.stdout).strip()[:200]}")
    paths = [line for line in p.stdout.splitlines()[1:] if line.strip()]
    outside = [path for path in paths if path not in (QUEUE, RECEIPTS)]
    if outside or not paths:
        raise Defer(f"conflict outside the bookkeeping pair: {', '.join(outside) or '(no path named)'}")
    return True


IDENTITY = (("GIT_AUTHOR_NAME", "user.name"), ("GIT_AUTHOR_EMAIL", "user.email"),
            ("GIT_COMMITTER_NAME", "user.name"), ("GIT_COMMITTER_EMAIL", "user.email"))


def _identity(clone: Path) -> dict | None:
    """The four GIT_* values a process with a throwaway HOME (the launcher's sandboxed lane, R8's refresh) needs to
    commit or merge: the operator's own variable when set, else the clone's effective user.name/user.email (read
    with the normal environment, so the operator's global gitconfig counts); None when one is empty."""
    conf = {c: subprocess.run(["git", "config", c], cwd=clone, capture_output=True, text=True).stdout.strip()
            for c in ("user.name", "user.email")}
    out = {var: os.environ.get(var) or conf[c] for var, c in IDENTITY}
    return out if all(out.values()) else None


def _refresh(worktree: Path, key: str, today: str) -> None:
    """R8's write, like R7's: THIS relay's work_record.py (main's code) in the TIP worktree, no token, throwaway HOME,
    and the clone's git identity for its merge (2026-12-07: the runner's lives only in the global gitconfig)."""
    ident = _identity(worktree)
    if ident is None:
        raise Defer("no git identity for the refresh merge (GIT_AUTHOR_*/GIT_COMMITTER_* or user.name/user.email)")
    with tempfile.TemporaryDirectory() as home:
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, **ident}
        p = subprocess.run([sys.executable, str(REPO / "jr" / "work_record.py"), "--demand-dir",
                            str(worktree / "docs" / "demand"), "--date", today, "refresh", key, "--onto", "origin/main"],
                           cwd=worktree, env=env, capture_output=True, text=True)
    if p.returncode != 0:
        raise Defer(f"work_record.py refresh refused: {(p.stderr or p.stdout).strip()[:200]}")


def _refreshed(clone: Path, key: str, tip: str, today: str, refresh) -> str:
    """R8: the merge commit of origin/main into TIP with the pair refreshed, in a throwaway worktree; returns TIP2.
    Nothing is pushed here."""
    main = _git(clone, "rev-parse", "origin/main")
    worktree = Path(tempfile.mkdtemp()) / f"refresh-{key}"
    _git(clone, "worktree", "add", "--detach", str(worktree), tip)
    try:
        refresh(worktree, key, today)
        _git(worktree, "commit", "-q", "--no-edit", "-m", f"chore(demand): refresh {key} onto main {main[:8]}")
        tip2 = _git(worktree, "rev-parse", "HEAD")
    finally:
        _git(clone, "worktree", "remove", "--force", str(worktree), check=False)
        _git(clone, "worktree", "prune", check=False)
    if _git(clone, "merge-base", "--all", "origin/main", tip2).split() != [main]:
        raise Defer("the refresh did not leave exactly one merge base with origin/main")
    return tip2


def _may_conflict(clone: Path, ref: str) -> bool:
    """R8's question for a PR head it will not refresh: may the PR be conflicted? A conflict outside the pair, or a
    merge-tree that cannot answer, is a yes (review BLOCK of #2978: it must not mask why the head was refused)."""
    try:
        return _pair_conflict(clone, ref)
    except Defer:
        return True


def _with_main_merges(clone: Path, tip: str, remote: str, number) -> str:
    """R8's remote when it is TIP plus clean merges of main and nothing else (the shape GitHub's update-branch, run by
    jr/chores.py's retry, writes); Defer otherwise. Each added commit: two parents, the first the commit before it in
    the chain (TIP at its end), the second on origin/main's first-parent chain (being reachable from main is not used:
    a side branch main merged later is reachable too), and a tree equal to the clean merge of the two.
    Proven: every byte of the remote is TIP's or main's, none written by hand. Not proven, and not needed: that GitHub
    wrote the merge; git keeps no record of which commits were main's tip."""
    def refuse(why):
        return Defer(f"the remote branch is not the local tip of PR #{number} ({why})")
    if not remote:
        raise refuse("no remote branch")
    if subprocess.run(["git", "merge-base", "--is-ancestor", tip, remote], cwd=clone).returncode != 0:
        raise refuse("it does not hold the local tip")
    chain = _git(clone, "rev-list", "--first-parent", f"{tip}..{remote}").split()
    added = set(_git(clone, "rev-list", f"{tip}..{remote}", "--not", "origin/main").split())
    if not chain or added != set(chain):
        raise refuse("it holds commits that are neither the local tip nor main")
    main_tips = set(_git(clone, "rev-list", "--first-parent", "origin/main").split())
    expected_first = None
    for commit in chain:                        # newest first
        parents = _git(clone, "rev-list", "--parents", "-n", "1", commit).split()[1:]
        if len(parents) != 2 or (expected_first and commit != expected_first):
            raise refuse(f"{commit[:8]} is not a merge of main")
        first, second = parents
        if second not in main_tips:
            raise refuse(f"{commit[:8]} merges a commit off main's first-parent chain")
        # bytes, not text: a conflict message names its paths raw, and a path need not be UTF-8 (review BLOCK of
        # #2978, seventh head); only the tree id of a clean merge is read, and it is ASCII
        clean = subprocess.run(["git", "merge-tree", "--write-tree", first, second], cwd=clone, capture_output=True)
        if clean.returncode != 0 or \
                clean.stdout.split()[:1] != [_git(clone, "rev-parse", f"{commit}^{{tree}}").encode()]:
            raise refuse(f"{commit[:8]} is not exactly the clean merge of its parents")
        expected_first = first
    if expected_first != tip:
        raise refuse("its merge chain does not start at the local tip")
    return remote


def _push(clone: Path, branch: str, new: str, old: str | None) -> None:
    """R5's push of NEW (never --force), ls-remote must equal it, and the local branch follows. When the clone has the
    branch checked out (the delegate leaves HEAD there), ref, index and worktree move together (`merge --ff-only`):
    an `update-ref` alone moved HEAD under a tree still at the old tip (2026-12-07, 15 staged differences). A dirty
    checked-out tree defers before any push."""
    head = subprocess.run(["git", "symbolic-ref", "-q", "HEAD"], cwd=clone,
                          capture_output=True, text=True).stdout.strip()
    checked_out = head == f"refs/heads/{branch}"
    if checked_out and _git(clone, "status", "--porcelain"):
        raise Defer(f"the clone has {branch} checked out with a dirty tree")
    _git(clone, "push", "origin", f"{new}:refs/heads/{branch}")
    if _git(clone, "ls-remote", "origin", f"refs/heads/{branch}").split()[:1] != [new]:
        raise Defer("ls-remote does not equal the pushed tip")
    if old and old != new:
        if checked_out:
            _git(clone, "merge", "-q", "--ff-only", new)
        else:
            _git(clone, "update-ref", f"refs/heads/{branch}", new, old)


def relay_branch(clone: Path, key: str, *, repo_slug: str, today: str, gh=default_gh, dry_run: bool = False,
                 checks=_sandboxed_checks, link=_link, refresh=_refresh) -> dict:
    branch = rw.branch_for(key)
    if not rw.safe_key(key):
        raise Defer(f"{key!r} is not a key the broker mints")
    existing = json.loads(gh("pr", "list", "--repo", repo_slug, "--head", branch, "--state", "all",
                             "--json", "number,isDraft,state") or "[]")
    if existing:
        # The operator's delegate may open its own PR, as a draft (2026-12-06: #2539 waited 17 h, because the agent
        # reviewer never looks at drafts). A resolver PR is code and must be ready, as when the relay opens it (R6);
        # board and hygiene drafts stay drafts for the demand canary's D6.
        # R8 holds for an OPEN PR of any class, draft or ready (2026-12-15: the launcher relays each item right after
        # its run, so the second item's PR opens before the first merges, and that merge conflicts it in the pair;
        # #2819, #2821 and #2854 then waited with no workflow). Only while the remote branch is TIP: never a commit
        # the relay did not push. Anything else existing (closed, merged, several): defer, as before.
        opened = [p for p in existing if isinstance(p, dict) and p.get("state") == "OPEN"]
        if len(existing) == 1 and len(opened) == 1:
            number = opened[0]["number"]
            tip = _git(clone, "rev-parse", f"refs/heads/{branch}")
            kind = work_class(_receipt(clone, tip, key))
            readies = kind == "resolver" and opened[0].get("isDraft") is True
            out = {"key": key, "branch": branch, "kind": kind, "tip": tip, "pr": number}
            # R8 judges the PR's head as GitHub sees it: the local tip, or the remote once it proves to be the local tip
            # plus GitHub's clean merges of main (review BLOCK of #2978: the local tip's merge base can hold an older
            # file than the PR head's, and report a conflict the PR does not have)
            remote = (_git(clone, "ls-remote", "origin", f"refs/heads/{branch}").split() or [""])[0]
            if remote and remote != tip:                # one snapshot of the PR head: the commit fetched is the one judged,
                # read from a ref of this invocation's own, and FETCH_HEAD left alone: every other fetch in the clone
                # writes and reads that one (review BLOCKs of #2978, fourth and fifth heads)
                head = f"refs/relay/pr-head/{uuid.uuid4().hex}"
                try:
                    _git(clone, "fetch", "-q", "--no-write-fetch-head", "origin", f"+refs/heads/{branch}:{head}")
                    remote = _git(clone, "rev-parse", head)
                finally:
                    _git(clone, "update-ref", "-d", head, check=False)
            base, foreign = tip, None
            if remote != tip:
                try:
                    base = _with_main_merges(clone, tip, remote, number)
                except Defer as refused:
                    foreign = refused
            if foreign is not None:
                # a remote the relay cannot vouch for is never refreshed; when it or the local tip may conflict, say why
                if any(_may_conflict(clone, ref) for ref in (tip, remote) if ref):
                    raise foreign
            elif _pair_conflict(clone, base):           # R8: a conflicted PR runs no workflow, ready or not
                if dry_run:
                    return {**out, "action": "would refresh"}
                tip2 = _refreshed(clone, key, base, today, refresh)
                worktree = Path(tempfile.mkdtemp()) / f"relay-{key}"
                _git(clone, "worktree", "add", "--detach", str(worktree), tip2)
                try:
                    checks(worktree, today)
                finally:
                    _git(clone, "worktree", "remove", "--force", str(worktree), check=False)
                    _git(clone, "worktree", "prune", check=False)
                _push(clone, branch, tip2, tip)
                out.update(tip=tip2, refreshed_from=base)
                if not readies:
                    return {**out, "action": "refreshed"}
            if readies:
                if dry_run:
                    return {**out, "action": "would ready"}
                gh("pr", "ready", str(number), "--repo", repo_slug)
                return {**out, "action": "ready"}
        raise Defer("a PR already exists for the branch")
    tip = _git(clone, "rev-parse", f"refs/heads/{branch}")
    bases = _git(clone, "merge-base", "--all", "origin/main", tip).split()
    if len(bases) != 1:
        raise Defer(f"diverged: {len(bases)} merge bases with origin/main")
    remote = _git(clone, "ls-remote", "origin", f"refs/heads/{branch}").split()
    if remote and subprocess.run(["git", "merge-base", "--is-ancestor", remote[0], tip], cwd=clone).returncode != 0:
        raise Defer("rewrite: the remote branch is not an ancestor of TIP")
    conflicted, refreshed_from = _pair_conflict(clone, tip), None
    if conflicted and not dry_run:                   # R8; a dry run reports "would refresh" below
        refreshed_from, tip = tip, _refreshed(clone, key, tip, today, refresh)
        bases = _git(clone, "merge-base", "--all", "origin/main", tip).split()
    receipt = _receipt(clone, tip, key)
    kind = work_class(receipt)
    if kind != "settle":
        _require_validated(clone, tip, key)
    changes = [tuple(line.split("\t", 1)) for line in
               _git(clone, "diff", "--name-status", "--no-renames", bases[0], tip).splitlines() if line]
    problems = path_problems(kind, changes, receipt) + commit_problems(clone, bases[0], tip)
    if problems:
        raise Defer("; ".join(problems)[:400])
    title = title_for(kind, key, receipt, _board_name(clone, tip, changes) if kind == "board" else None)
    out = {"key": key, "branch": branch, "kind": kind, "tip": tip, "title": title}
    if dry_run:
        return {**out, "action": "would refresh" if conflicted else "would relay"}
    if refreshed_from:
        out["refreshed_from"] = refreshed_from
    worktree = Path(tempfile.mkdtemp()) / f"relay-{key}"
    _git(clone, "worktree", "add", "--detach", str(worktree), tip)
    try:
        checks(worktree, today)
        _push(clone, branch, tip, refreshed_from)
        body = (f"Demand work: {key}\n\nRelayed by jr/relay.py at TIP `{tip}` (validate.py and "
                f"work_record.py check passed there). Never merged by the relay.")
        # A resolver PR is code: it opens ready so the agent reviewer (which never looks at drafts) and the code canary
        # take it (2026-12-04: #2204/#2253 waited as drafts since Nov 28). Board and hygiene PRs stay drafts: the
        # demand canary's D6 marks them ready itself once its gates pass.
        draft = [] if kind == "resolver" else ["--draft"]
        url = gh("pr", "create", "--repo", repo_slug, "--base", "main", "--head", branch, *draft,
                 "--title", title, "--body", body, "--label", LABEL).splitlines()[-1].strip()
        out.update(action="relayed", pr=url)
        if not receipt.get("pr_url") and kind != "settle":
            link(worktree, key, url, today)
            _git(worktree, "add", "-A", DEMAND_DIR)
            _git(worktree, "commit", "-q", "-m", f"chore(demand): link work {key} to draft PR #{url.rsplit('/', 1)[-1]}")
            tip2 = _git(worktree, "rev-parse", "HEAD")
            checks(worktree, today)
            _push(clone, branch, tip2, tip)
            out["tip2"] = tip2
        return out
    finally:
        _git(clone, "worktree", "remove", "--force", str(worktree), check=False)
        _git(clone, "worktree", "prune", check=False)


DELEGATE_SCRIPT = "delegate_coder.py"


def _procs() -> list[list[str]]:
    """The argv of every process whose command line names the delegate's script (Linux: pgrep + /proc)."""
    p = subprocess.run(["pgrep", "-f", r"delegate_coder\.py"], capture_output=True, text=True)
    out = []
    for pid in p.stdout.split():
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            continue                                    # gone since pgrep listed it
        argv = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
        if argv:
            out.append(argv)
    return out


def _script(argv: list[str]) -> str:
    """The script an interpreter runs: the first argument after the interpreter and its leading `-` flags."""
    i = 1
    while i < len(argv) and argv[i].startswith("-"):
        i += 1
    return argv[i] if i < len(argv) else ""


def _repo_arg(argv: list[str]) -> str | None:
    for i, a in enumerate(argv):
        if a == "--repo" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--repo="):
            return a.split("=", 1)[1]
    return None


def delegate_alive(clone: Path, procs: list[list[str]] | None = None) -> bool:
    """A coding delegate is working in THIS clone: a process whose own script is delegate_coder.py and whose
    `--repo` is this clone (realpath). Not a shell or grep that names the file, not the lane wrapper that passes it as
    `--fallback-delegate`, not a review or research delegate in another clone (2026-12-07: `pgrep -f delegate_coder`
    matched an operator's ssh shell and deferred a launch). `procs` is the argv list, injectable for tests."""
    here = os.path.realpath(clone)
    for argv in (procs if procs is not None else _procs()):
        repo = _repo_arg(argv)
        if Path(_script(argv)).name == DELEGATE_SCRIPT and repo and os.path.realpath(repo) == here:
            return True
    return False


def candidates(clone: Path) -> list[str]:
    """Local jr/research-<key> branches with commits not on origin/main."""
    keys = []
    # for-each-ref matches whole path components: list refs/heads/jr/ and keep the research prefix
    for ref in _git(clone, "for-each-ref", "--format=%(refname:short)", "refs/heads/jr/").splitlines():
        if ref.startswith(rw.BRANCH_PREFIX) and _git(clone, "rev-list", "--count", f"origin/main..{ref}") != "0":
            keys.append(ref[len(rw.BRANCH_PREFIX):])
    return keys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--clone", required=True, help="the executor's clone holding the local research branches")
    ap.add_argument("--repo-slug", default=os.environ.get("GITHUB_REPOSITORY", "fcavalcantirj/esp-atlas"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    clone = Path(a.clone)
    today = datetime.now(timezone.utc).date().isoformat()
    if delegate_alive(clone):
        print(json.dumps({"action": "defer", "reason": "the coding delegate is still running"}))
        return 0
    _git(clone, "fetch", "-q", "origin")
    results = []
    for key in candidates(clone):
        try:
            r = relay_branch(clone, key, repo_slug=a.repo_slug, today=today, dry_run=a.dry_run)
        except (Defer, subprocess.CalledProcessError) as e:
            r = {"key": key, "action": "defer", "reason": str(e)[:400]}
        results.append(r)
        print(json.dumps(r))
    print(json.dumps({"summary": {k: sum(1 for r in results if r.get("action") == k)
                                  for k in ("relayed", "ready", "refreshed", "would relay", "would refresh",
                                            "defer")}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
