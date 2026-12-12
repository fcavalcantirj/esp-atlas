#!/usr/bin/env python3
"""The mover of `jr-trusted`: the tag every trusted gate runs its code from (DEPLOY.md "Moving jr-trusted").

A gate change reaches the gates only when the tag moves. This gate moves it, from the trusted-tag workflow, when
every rule allows; anything it cannot prove leaves the tag where it is, and the owner's account stays the manual
fallback. The rules, in order:

  T1  switches: main's `jr/autonomy.json` has `trusted_tag_automove: true` (a reviewed PR turns it on) and the
      repository variable JR_TAG_AUTOMOVE is not "0" (the instant kill). Off: nothing else is read.
  T2  the candidate X: the newest first-parent commit of main after the tag whose committer date is at least 24 h old
      (the soak, the owner's audit window) and whose `validate` push run at exactly X concluded `success` (a commit
      with no such run, or a red or unfinished one, is skipped for an older one). The tag must be an ancestor of X;
      a tag off main's history, or not an ancestor of X, is refused.
  T3  the closure diff: the gates' import closure (scripts/trusted_closure.py) at the tag and at X, each with the
      gate list the running code holds plus the one X holds. No file differs: noop, the gates' code is unchanged.
  T4  provenance, fail closed: every first-parent commit in (tag, X] that touches a file of either closure must be
      the owner's merge, a machine merge (github-actions, espatlas-jr) of a PR with a trusted agent-review PASS at
      that PR's exact head (jr/agent_review.py verdict_for_head, the code canary's reader), or a direct push (only an
      admin can push main): no PR, and a committer that is not GitHub. No PR for a commit GitHub made (committer
      `GitHub <noreply@github.com>`, every API and UI merge) is a missing association and refuses. Anything else, a
      commit of a PR that is not its merge commit included, refuses the move.
  T5  the move: `git push --force-with-lease=refs/tags/jr-trusted:<tag> X:refs/tags/jr-trusted` over ssh with the
      deploy key, then `git ls-remote` must show X.

Every decision is printed with its rule id and written to the job summary ($GITHUB_STEP_SUMMARY). `--dry-run`
decides and never pushes. Exit 0 on a move, a noop, a refusal or off; 1 when the push failed or ls-remote does not
show X (the move did not happen as decided); 2 when an input is unreadable.

    python3 -I trusted/scripts/trusted_tag.py --repo main --key-file "$RUNNER_TEMP/jr-trusted-tag.key"   # in Actions
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "jr"))

import agent_review  # noqa: E402  (verdict_for_head: the one reader of a verdict comment)
import demand_canary  # noqa: E402  (switches, trusted_autonomy, default_gh)
import trusted_closure as tc  # noqa: E402

FLAG, VARIABLE = "trusted_tag_automove", "JR_TAG_AUTOMOVE"
TAG_REF = "refs/tags/jr-trusted"
SOAK = timedelta(hours=24)
WORKFLOW = "validate.yml"
OWNER = "fcavalcantirj"
MACHINE_MERGERS = ("github-actions[bot]", "github-actions", "espatlas-jr")
GITHUB_COMMITTER = ("GitHub", "noreply@github.com")      # name OR email: either one marks a merge GitHub made
Unreadable = demand_canary.Unreadable


# --- inputs -------------------------------------------------------------------------------------------------------
def make_git(repo: Path):
    def git(*args: str) -> str:
        p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            raise Unreadable(f"git {' '.join(args[:3])}: {p.stderr.strip()[:200]}")
        return p.stdout
    return git


def _ok(repo: Path, *args: str) -> bool:
    """git's yes/no answers (merge-base --is-ancestor, rev-parse --verify --quiet): exit 0 yes, 1 no, else unreadable."""
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=120)
    if p.returncode not in (0, 1):
        raise Unreadable(f"git {' '.join(args[:3])}: {p.stderr.strip()[:200]}")
    return p.returncode == 0


def _json(text: str):
    """gh's answer as JSON; `--paginate` may print one array per page, which are joined."""
    text = (text or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    out, dec, i = [], json.JSONDecoder(), 0
    try:
        while i < len(text):
            doc, i = dec.raw_decode(text, i)
            if not isinstance(doc, list):
                raise Unreadable("gh answer is not JSON")
            out += doc
            while i < len(text) and text[i].isspace():
                i += 1
    except json.JSONDecodeError as e:
        raise Unreadable(f"gh answer is not JSON: {e}") from e
    return out


def gates_at(repo: Path, ref: str) -> tuple:
    """The GATES literal of `ref`'s scripts/trusted_closure.py, read as data (never run); () when the file is absent."""
    git = make_git(repo)
    if not git("ls-tree", "--name-only", ref, "--", "scripts/trusted_closure.py").strip():
        return ()
    text = git("show", f"{ref}:scripts/trusted_closure.py")
    try:
        for node in ast.parse(text).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "GATES" for t in node.targets):
                gates = ast.literal_eval(node.value)
                if isinstance(gates, (tuple, list)) and all(isinstance(g, str) for g in gates):
                    return tuple(gates)
    except (SyntaxError, ValueError) as e:
        raise Unreadable(f"GATES at {ref[:8]} unreadable: {e}") from e
    raise Unreadable(f"no GATES literal in scripts/trusted_closure.py at {ref[:8]}")


def closure_at(repo: Path, ref: str) -> list[str]:
    gates = tuple(dict.fromkeys(tc.GATES + gates_at(repo, ref)))
    try:
        return tc._closure_at(repo, ref, gates)
    except (subprocess.CalledProcessError, OSError, SyntaxError, UnicodeDecodeError) as e:
        raise Unreadable(f"the gates' closure at {ref[:8]} unreadable: {e}") from e


def validate_run(gh, slug: str, sha: str) -> dict | None:
    """The newest `validate` run for event push at exactly `sha`, or None."""
    doc = _json(gh("api", f"repos/{slug}/actions/workflows/{WORKFLOW}/runs?head_sha={sha}&event=push&per_page=20"))
    runs = doc.get("workflow_runs") if isinstance(doc, dict) else None
    if not isinstance(runs, list):
        raise Unreadable(f"validate runs for {sha[:8]} unreadable")
    runs = [r for r in runs if isinstance(r, dict) and r.get("head_sha") == sha and r.get("event") == "push"]
    return max(runs, key=lambda r: int(r.get("id") or 0)) if runs else None


def made_by_github(committer: tuple[str, str]) -> bool:
    """GitHub commits every merge it makes (API, UI, auto-merge) as `GitHub <noreply@github.com>` (web-flow)."""
    name, email = committer
    return name.strip() == GITHUB_COMMITTER[0] or email.strip().lower() == GITHUB_COMMITTER[1]


def provenance(gh, slug: str, sha: str, committer: tuple[str, str]) -> tuple[bool, str]:
    """(accepted, why) for one first-parent commit that touches the gates' closure; `committer` = (name, email)."""
    pulls = _json(gh("api", f"repos/{slug}/commits/{sha}/pulls?per_page=100"))
    if not isinstance(pulls, list):
        raise Unreadable(f"the PRs of {sha[:8]} unreadable")
    if not pulls:
        if made_by_github(committer):
            # commits/{sha}/pulls can lag or come back empty for a merge GitHub made: never read that as a direct push
            return False, (f"no PR found for a GitHub-made merge commit (committer {committer[0]} <{committer[1]}>): "
                           "association missing, refusing")
        return True, (f"no PR introduced it: accepted, a direct push to main by {committer[0]} <{committer[1]}> "
                      "(only an admin can push main)")
    merged = [p for p in pulls if isinstance(p, dict) and p.get("merge_commit_sha") == sha and p.get("merged_at")]
    if not merged:
        return False, (f"it belongs to PR {', '.join('#' + str(p.get('number')) for p in pulls if isinstance(p, dict))} "
                       "but is no PR's merge commit (a rebase merge?)")
    n = int(merged[0]["number"])
    pr = _json(gh("api", f"repos/{slug}/pulls/{n}"))
    if not isinstance(pr, dict):
        raise Unreadable(f"PR #{n} unreadable")
    who = str((pr.get("merged_by") or {}).get("login") or "")
    head = str((pr.get("head") or {}).get("sha") or "").lower()
    if who == OWNER:
        return True, f"#{n} merged by {who}: accepted (the owner)"
    if who not in MACHINE_MERGERS:
        return False, f"#{n} merged by {who or 'nobody known'}, neither the owner nor a machine merger"
    comments = _json(gh("api", f"repos/{slug}/issues/{n}/comments?per_page=100", "--paginate"))
    if not isinstance(comments, list):
        raise Unreadable(f"the comments of #{n} unreadable")
    v = agent_review.verdict_for_head(comments, head) if head else None
    if v and v["verdict"] == "PASS":
        return True, (f"#{n} merged by {who}: accepted, a trusted agent-review PASS at its exact head {head[:8]}"
                      + (f" ({v['lane']} lane)" if v.get("lane") else ""))
    return False, (f"#{n} merged by {who} with " + (f"a {v['verdict']}" if v else "no trusted PASS")
                   + f" at its exact head {head[:8] or '?'}")


# --- the decision -------------------------------------------------------------------------------------------------
def decide(*, repo: Path, slug: str, now: datetime, env: dict, autonomy_path: Path, gh, remote_tag, push,
           main_ref: str = "origin/main", dry_run: bool = False, out=None, log: list | None = None) -> str:
    """T1-T5; returns off | noop | refuse | dry_run | moved | push_failed | verify_failed. Unreadable raises."""
    out = out or sys.stdout
    log = [] if log is None else log

    def say(s: str) -> None:
        print(s, file=out)
        log.append(s)

    repo = Path(repo)
    git = make_git(repo)
    on, why = demand_canary.switches(autonomy_path, env, flag=FLAG, variable=VARIABLE)
    say(why.replace("D1 ", "T1 ").replace("D2 ", "T1 ").replace("; T1 ", "; "))
    if not on:
        return "off"

    old = (remote_tag() or "").strip().lower()
    if not old:
        raise Unreadable("the remote has no refs/tags/jr-trusted")
    if not _ok(repo, "rev-parse", "--verify", "--quiet", f"{old}^{{commit}}"):
        raise Unreadable(f"the tag's commit {old[:8]} is not in this checkout (fetch-depth 0?)")
    tip = git("rev-parse", f"{main_ref}^{{commit}}").strip()
    if not _ok(repo, "merge-base", "--is-ancestor", old, tip):
        say(f"T2 the tag {old[:8]} is not on main's history ({main_ref} {tip[:8]}): refused, a person moves it back")
        return "refuse"
    rows = [line.split() for line in git("log", "--first-parent", "--format=%H %ct", f"{old}..{tip}").splitlines()
            if line.strip()]
    say(f"T2 tag {old[:8]}, {main_ref} {tip[:8]}: {len(rows)} first-parent commit(s) after the tag")
    x = None
    young = 0
    for sha, ct in rows:
        age = now - datetime.fromtimestamp(int(ct), tz=timezone.utc)
        if age < SOAK:
            young += 1
            continue
        run = validate_run(gh, slug, sha)
        if run is None:
            say(f"T2 {sha[:8]} has no validate push run: skipped")
            continue
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            say(f"T2 {sha[:8]} validate push run {run.get('id')} is {run.get('status')}/{run.get('conclusion')}: skipped")
            continue
        x = sha
        say(f"T2 candidate {x[:8]}: committed {int(age.total_seconds() // 3600)} h ago, validate push run "
            f"{run.get('id')} success")
        break
    if young:
        say(f"T2 {young} commit(s) younger than the 24 h soak skipped")
    if x is None:
        say("T2 no commit after the tag has soaked 24 h with a green validate push run: noop")
        return "noop"
    if x == old or not _ok(repo, "merge-base", "--is-ancestor", old, x):
        say(f"T2 the tag {old[:8]} is not an ancestor of the candidate {x[:8]}: refused, the tag stays")
        return "refuse"

    files = sorted(set(closure_at(repo, old)) | set(closure_at(repo, x)))
    read_old, read_new = tc.read_ref(repo, old), tc.read_ref(repo, x)
    differ = tc.skew(files, read_old, read_new)
    say(f"T3 closure {old} {tc.closure_hash(files, read_old)} -> {x} {tc.closure_hash(files, read_new)}: "
        f"{len(differ)} of {len(files)} module(s) differ")
    for rel in differ:
        say(f"  {rel}")
    if not differ:
        say("T3 the gates' code is unchanged: noop")
        return "noop"

    watched = set(files)
    commits = list(reversed(git("log", "--first-parent", "--format=%H", f"{old}..{x}").split()))
    refused = 0
    checked = 0
    for sha in commits:
        touched = set(git("diff", "--name-only", "--no-renames", f"{sha}^1", sha).splitlines()) & watched
        if not touched:
            continue
        checked += 1
        name, _, email = git("log", "-1", "--format=%cn%x00%ce", sha).strip().partition("\0")
        ok, why = provenance(gh, slug, sha, (name, email))
        refused += not ok
        say(f"T4 {sha[:8]} ({', '.join(sorted(touched)[:3])}{', ...' if len(touched) > 3 else ''}): "
            + (why if ok else f"REFUSED: {why}"))
    say(f"T4 {checked} of {len(commits)} commit(s) in ({old[:8]}, {x[:8]}] touch the closure; {refused} refused")
    if refused:
        say("T4 the move is refused; the tag stays until a person reads the commit(s) above and moves it by hand")
        return "refuse"

    if dry_run:
        say(f"T5 dry run: would move jr-trusted {old} -> {x}")
        return "dry_run"
    try:
        push(x, old)
    except Exception as e:  # noqa: BLE001 — any failure to push is a reported failure, never a success
        say(f"T5 push of {x} to {TAG_REF} failed: {str(e)[:300]}")
        return "push_failed"
    try:
        now_at = (remote_tag() or "").strip().lower()
    except Exception as e:  # noqa: BLE001
        now_at = f"unreadable ({str(e)[:120]})"
    if now_at != x:
        say(f"T5 pushed, but ls-remote shows jr-trusted at {now_at or 'nothing'}, not {x}: the move is NOT verified")
        return "verify_failed"
    say(f"T5 moved jr-trusted {old} -> {x}; ls-remote shows {x}")
    return "moved"


# --- the effects (production) -------------------------------------------------------------------------------------
def make_remote_tag(url: str):
    """The commit the remote's jr-trusted names (peeled when annotated), '' when the tag is missing."""
    def read() -> str:
        p = subprocess.run(["git", "ls-remote", url, TAG_REF, f"{TAG_REF}^{{}}"], capture_output=True, text=True,
                           timeout=120, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if p.returncode != 0:
            raise Unreadable(f"git ls-remote: {p.stderr.strip()[:200]}")
        refs = {ref.strip(): sha for sha, ref in (line.split("\t", 1) for line in p.stdout.splitlines() if "\t" in line)}
        return (refs.get(f"{TAG_REF}^{{}}") or refs.get(TAG_REF) or "").strip()
    return read


def make_push(repo: Path, url: str, key_file: Path | None):
    """Push X to the tag only while the remote still holds `old` (a lease: a move by hand meanwhile wins)."""
    def push(sha: str, old: str) -> None:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        if key_file is not None:
            key = Path(key_file)
            if not key.is_file() or key.stat().st_size == 0:
                raise RuntimeError(f"no deploy key at {key} (environment secret JR_TRUSTED_TAG_KEY)")
            env["GIT_SSH_COMMAND"] = (f"ssh -F /dev/null -i {shlex.quote(str(key))} -o IdentitiesOnly=yes "
                                      "-o StrictHostKeyChecking=accept-new")
        p = subprocess.run(["git", "push", f"--force-with-lease={TAG_REF}:{old}", url, f"{sha}:{TAG_REF}"],
                           cwd=repo, env=env, capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            raise RuntimeError(f"git push: {(p.stderr or p.stdout).strip()[-300:]}")
    return push


def write_summary(outcome: str, log: list) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(f"## trusted-tag: {outcome}\n\n```\n" + "\n".join(log).replace("```", "'''") + "\n```\n")


def main(argv=None, *, gh=None, remote_tag=None, push=None, now=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", type=Path, default=REPO,
                    help="main's checkout with full history (CI: main/, while this code runs from the tag's trusted/)")
    ap.add_argument("--main-ref", default="origin/main")
    ap.add_argument("--repo-slug", default=os.environ.get("GITHUB_REPOSITORY", "fcavalcantirj/esp-atlas"))
    ap.add_argument("--key-file", type=Path, default=None, help="the deploy key (CI: written from the environment secret)")
    ap.add_argument("--autonomy", type=Path, default=None,
                    help="the switch file to read (default: jr/autonomy.json as committed on --main-ref)")
    ap.add_argument("--dry-run", action="store_true", help="decide and print; never push")
    a = ap.parse_args(argv)
    log: list = []
    try:
        autonomy = a.autonomy or demand_canary.trusted_autonomy(a.main_ref, a.repo)
        outcome = decide(repo=a.repo, slug=a.repo_slug, now=now or datetime.now(timezone.utc), env=dict(os.environ),
                         autonomy_path=autonomy, gh=gh or demand_canary.default_gh,
                         remote_tag=remote_tag or make_remote_tag(f"https://github.com/{a.repo_slug}.git"),
                         push=push or make_push(a.repo, f"git@github.com:{a.repo_slug}.git", a.key_file),
                         main_ref=a.main_ref, dry_run=a.dry_run, log=log)
    except Unreadable as e:
        print(f"trusted tag: cannot decide: {e}", file=sys.stderr)
        log.append(f"cannot decide: {e}")
        write_summary("unreadable", log)
        return 2
    print(f"outcome: {outcome}")
    write_summary(outcome, log)
    return 1 if outcome in ("push_failed", "verify_failed") else 0


if __name__ == "__main__":
    sys.exit(main())
