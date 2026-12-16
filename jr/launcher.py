"""EspAtlas Jr — the daily demand-work launcher (jr/launcher.py; replaces the runner's unversioned jr-daily.sh logic).

Once a day the operator's scheduler runs this from Jr's executor clone. For every LIVE receipt of main's
docs/demand/work-receipts.json it decides — with the repo's own rules only — whether the coding delegate may
work on it today, then runs the delegate on each eligible item ONE AT A TIME, and after each run hands the
branch to jr/relay.py (push + ONE draft PR, never merge). No hosts, users or paths are written here: the
operator passes them as environment variables.

Eligibility, per key (unchanged from the runner script it replaces):
  E1 `work_record.launchable`: a key the broker mints, on branch jr/research-<key>;
  E2 `work_record.launch_state` of main's receipt is `free` (busy/exhausted/unreadable skip, fail closed);
  E3 the same for the local branch's receipt and the remote branch's receipt when those exist; a branch whose tip
     is an ancestor of origin/main carries no work and its receipt is an old copy of main's, so it is not read
     (a stale local one is deleted, one line `DROP <key>: …`), so a retry needs no hand cleanup;
  E4 no PR exists for the branch in any state.
Each run hands the delegate the git identity its sandbox cannot read from ~/.gitconfig (GIT_AUTHOR_*/GIT_COMMITTER_*:
the operator's variable, else the exec clone's user.name/user.email; neither means SKIP, no provider run), and
resets the clone (`reset --hard` + `clean -fd`) before the delegate and after it returns, so uncommitted
leftovers of a failed run never reach the next checkout.
It never cleans or detaches while a delegate is alive (relay.delegate_alive: delegate_coder.py working in THIS
clone): a run that starts with one alive defers, an item is skipped before its run, and after the lane returns
the tree is left to the delegate, without the relay or the final detach.
After its items, and on a day with none, it starts the relay passes and exits: a detached process of its own
(`--relay-passes`, like the delegate) runs a pass every RELAY_EVERY seconds until RELAY_QUIET passes in a row relay,
ready and refresh nothing, at most RELAY_PASSES; never while a delegate is alive, never in a dry run. Every item edits
the tail of the demand pair, so each merge of the day conflicts the day's other PRs and only a relay pass refreshes
them (R8; 2026-12-15: the last pass ran at 16:35Z, the first merge landed at 16:37:56Z). Detached, the passes are
outside the daily unit's TimeoutStartSec (KillMode=process) and its jr-delegate.lock (the child gets fds 0-2 only).

    JR_EXEC_CLONE=… JR_DELEGATE=… JR_DELEGATE_PYTHON=… python3 jr/launcher.py [--dry-run] [--today YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "jr"), str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]

import work_record  # noqa: E402
from relay import IDENTITY, _identity, delegate_alive  # noqa: E402,F401  (one helper each, shared with the relay)

RECEIPTS = "docs/demand/work-receipts.json"
PROMPT = "docs/demand/EXECUTOR-PROMPT.md"


def _git(clone: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=clone, capture_output=True, text=True, check=check)


def _state(text: str | None, key: str, today: str) -> str:
    if text is None:
        return "absent"
    try:
        return work_record.launch_state(text, key, today=today)
    except work_record.RecordError:
        return "unreadable"


REPO_SLUG = os.environ.get("GITHUB_REPOSITORY", "fcavalcantirj/esp-atlas")


def _behind_main(clone: Path, ref: str) -> bool:
    """True only when `ref` is an ancestor of origin/main (no commit of work); any git error is False (keep the rule)."""
    return _git(clone, "merge-base", "--is-ancestor", ref, "origin/main", check=False).returncode == 0


def decide(clone: Path, today: str, gh, repo_slug: str = REPO_SLUG,
           dry_run: bool = False) -> tuple[list[tuple[str, str]], list[str]]:
    """((key, branch) to launch, [one line per skipped key with its reason]). A dry run deletes nothing."""
    main_text = _git(clone, "show", f"origin/main:{RECEIPTS}").stdout
    ok, unsafe = work_record.launchable(main_text)
    lines = [f"SKIP-UNSAFE {u}" for u in unsafe]
    launch = []
    for key, branch in ok:
        st = _state(main_text, key, today)
        if st != "free":
            if st == "exhausted":       # the old script's words: the checkup reads these lines
                lines.append(f"EXHAUSTED {key}: past its research window on main; needs a human settle or work_record.py retry")
            elif st != "busy":
                lines.append(f"SKIP-UNVERIFIED {key}: main receipt {st}")
            continue
        tip = _git(clone, "rev-parse", "--verify", "-q", f"refs/heads/{branch}", check=False).stdout.strip()
        stale = bool(tip) and _behind_main(clone, tip)
        if stale:
            if dry_run:
                lines.append(f"DROP {key}: stale local branch {tip[:8]} is behind main, no work (dry-run: kept)")
            elif _git(clone, "branch", "-D", branch, check=False).returncode == 0:
                lines.append(f"DROP {key}: stale local branch {tip[:8]} is behind main, no work")
            else:
                lines.append(f"SKIP {key}: stale local branch {tip[:8]} could not be deleted")
                continue
        local = _git(clone, "show", f"refs/heads/{branch}:{RECEIPTS}", check=False)
        if not stale and local.returncode == 0 and (s := _state(local.stdout, key, today)) != "free":
            lines.append(f"SKIP {key}: local branch receipt {s}")
            continue
        remote = _git(clone, "ls-remote", "--heads", "origin", f"refs/heads/{branch}", check=False)
        if remote.returncode != 0:
            lines.append(f"SKIP {key}: ls-remote failed")
            continue
        if remote.stdout.strip():
            if _git(clone, "fetch", "-q", "origin", branch, check=False).returncode != 0:
                lines.append(f"SKIP {key}: branch fetch failed")
                continue
            r = _git(clone, "show", f"FETCH_HEAD:{RECEIPTS}", check=False)
            if not _behind_main(clone, "FETCH_HEAD") and \
                    (s := _state(r.stdout if r.returncode == 0 else None, key, today)) != "free":
                lines.append(f"SKIP {key}: remote branch receipt {s}")
                continue
        try:
            prs = json.loads(gh("pr", "list", "--repo", repo_slug, "--head", branch, "--state", "all", "--json", "url") or "[]")
        except Exception as e:  # noqa: BLE001 — unreadable means skip (fail closed)
            lines.append(f"SKIP {key}: gh pr list failed ({str(e)[:80]})")
            continue
        if prs:
            lines.append(f"SKIP {key}: {len(prs)} PR(s) from {branch}")
            continue
        launch.append((key, branch))
    return launch, lines


def default_gh(*args: str) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


LANES = Path(__file__).resolve().parent / "model_lanes.py"


def delegate_argv(env: dict, clone: Path, branch: str, today: str, key: str, task: str) -> list[str]:
    """The coding delegate through jr/model_lanes.py on the `research` lane (the launcher runs only demand work): the
    Claude delegate (JR_DELEGATE) first with these exact arguments, the sandboxed OpenAI worker on a provider failure.
    Research reads live vendor pages and the OpenAI sandbox has no network by design (SPEC-model-providers.md,
    amendment 2026-12-13). JR_LANES_PYTHON is the interpreter that has jr/requirements-agents.txt; without it, the
    delegate's own."""
    py = env.get("JR_LANES_PYTHON") or env["JR_DELEGATE_PYTHON"]
    return [py, str(LANES), "delegate", "--fallback-python", env["JR_DELEGATE_PYTHON"],
            "--fallback-delegate", env["JR_DELEGATE"], "--lane", "research", "--",
            "--repo", str(clone), "--branch", branch, "--background", "--message", f"jr-daily executor {today} {key}",
            "--task", task]


def _clean(clone: Path) -> None:
    """Drop uncommitted leftovers (a staged stamp of a failed run): committed work on any branch is untouched."""
    _git(clone, "reset", "-q", "--hard")
    _git(clone, "clean", "-qfd")


def run_one(clone: Path, key: str, branch: str, today: str, env: dict) -> dict:
    """The delegate on one item, waited for; then the relay. Both from main's code."""
    if delegate_alive(clone):
        return {"key": key, "verdict": "SKIP", "line": f"SKIP {key}: the coding delegate is still running"}
    _clean(clone)
    _git(clone, "checkout", "-q", "--detach", "origin/main")
    ident = _identity(clone)
    if ident is None:
        return {"key": key, "verdict": "SKIP",
                "line": f"SKIP {key}: the exec clone has no git identity (user.name/user.email)"}
    # PYTHON= names this interpreter (Jr's, with the repo's dependencies): the coding lane's sandbox runs pytest,
    # scripts/validate.py and jr/work_record.py with it, not with its own SDK venv (model_lanes.task_context)
    task = (_git(clone, "show", f"origin/main:{PROMPT}").stdout
            + f"\n\n## This run\nWORK_KEY={key}\nBRANCH={branch}\nTODAY={today}\n"
            + f"PYTHON={sys.executable} (the interpreter with the repo's dependencies: run pytest, scripts/validate.py "
            + "and jr/work_record.py with it)")
    denv = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "ANTHROPIC_API_KEY")}
    denv.update(ident)
    p = subprocess.run(delegate_argv(env, clone, branch, today, key, task), capture_output=True, text=True, env=denv)
    try:
        launched = json.loads(p.stdout)
    except ValueError:
        return {"key": key, "verdict": "UNREADABLE", "stdout": p.stdout[-400:], "stderr": p.stderr[-400:]}
    if launched.get("verdict") != "LAUNCHED":
        return {"key": key, **{k: launched.get(k) for k in ("verdict", "reason")}}
    pid = launched.get("pid")
    while pid and _alive(int(pid)):
        time.sleep(30)
    verdict = _last_json(launched.get("log"))
    if delegate_alive(clone):                       # its tree is still being written: no clean, no detach, no relay
        return {"key": key, "verdict": (verdict or {}).get("verdict"), "delegate": "still running"}
    _clean(clone)
    _git(clone, "checkout", "-q", "--detach", "origin/main")
    relay = subprocess.run([sys.executable, str(clone / "jr" / "relay.py"), "--clone", str(clone)],
                           capture_output=True, text=True)
    return {"key": key, "verdict": (verdict or {}).get("verdict"), "relay": relay.stdout.strip().splitlines()[-3:]}


RELAY_EVERY = 15 * 60        # a demand PR's checks and its canary merge take about 11 minutes (#2854, 2026-12-15)
RELAY_PASSES = 10            # at most 2.5 hours of passes
RELAY_QUIET = 2              # passes in a row that move nothing end the passes
MOVED = ("relayed", "ready", "refreshed")


def _relay_pass(clone: Path) -> dict | None:
    """One run of main's relay in the exec clone, as run_one calls it; its summary, or None when the last line is
    not one (the relay deferred as a whole, or failed)."""
    p = subprocess.run([sys.executable, str(clone / "jr" / "relay.py"), "--clone", str(clone)],
                       capture_output=True, text=True)
    lines = p.stdout.strip().splitlines()
    try:
        summary = json.loads(lines[-1]).get("summary") if lines else None
    except (ValueError, AttributeError):
        return None
    return summary if isinstance(summary, dict) else None


def relay_passes(clone: Path, *, say=print, sleep=time.sleep, relay=_relay_pass) -> None:
    """The passes after the items: a merge of the day conflicts the others in the pair, the next pass refreshes them."""
    quiet = 0
    for n in range(1, RELAY_PASSES + 1):
        sleep(RELAY_EVERY)
        if delegate_alive(clone):
            say(f"relay pass {n}: defer, the coding delegate is alive")
            return
        summary = relay(clone)
        say(f"relay pass {n}: {json.dumps(summary)}")
        moved = sum(v for k, v in (summary or {}).items() if k in MOVED and isinstance(v, int))
        quiet = 0 if moved else quiet + 1
        if quiet >= RELAY_QUIET:
            return


def start_passes(clone: Path, *, script: Path | None = None) -> int:
    """The relay passes as a detached child (its own session, stdin closed, the log as stdout): the entry point exits
    after starting it, and flock(1)'s lock fd, which only the entry point inherited, is not passed on (close_fds)."""
    sys.stdout.flush()
    p = subprocess.Popen([sys.executable, str(script or Path(__file__).resolve()), "--relay-passes"],
                         env={**os.environ, "JR_EXEC_CLONE": str(clone)}, stdin=subprocess.DEVNULL,
                         start_new_session=True)
    return p.pid


def _passes_started(clone: Path) -> None:
    print(f"relay passes started: pid {start_passes(clone)}", flush=True)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _last_json(path) -> dict | None:
    try:
        text = Path(path).read_text()
    except (OSError, TypeError):
        return None
    i = text.rfind("\n{")
    try:
        return json.loads(text[i + 1:] if i >= 0 else text)
    except ValueError:
        return None


def main(argv=None) -> int:
    try:    # the daily log is a file: block-buffered, it held 2 lines for the first 1.5 h of a launch (2026-12-16)
        sys.stdout.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--today", default=datetime.now(timezone.utc).date().isoformat())
    ap.add_argument("--relay-passes", action="store_true", help="the detached relay passes the launcher starts")
    a = ap.parse_args(argv)
    env = dict(os.environ)
    if a.relay_passes:
        relay_passes(Path(env.get("JR_EXEC_CLONE") or "."), say=lambda line: print(line, flush=True))
        return 0
    missing = [k for k in ("JR_EXEC_CLONE", "JR_DELEGATE", "JR_DELEGATE_PYTHON") if not env.get(k)]
    if missing and not a.dry_run:
        print(f"launcher: missing {', '.join(missing)}", file=sys.stderr)
        return 2
    clone = Path(env.get("JR_EXEC_CLONE") or ".")
    if delegate_alive(clone):   # before the dirty check, the detach and decide()'s DROP: the tree is the delegate's
        print("defer: the coding delegate is still running")
        return 0
    if _git(clone, "status", "--porcelain").stdout.strip():
        print("ABORT: exec clone dirty")
        return 1
    _git(clone, "fetch", "-q", "origin", "main")
    _git(clone, "checkout", "-q", "--detach", "origin/main")
    launch, lines = decide(clone, a.today, default_gh, dry_run=a.dry_run)
    for line in lines:
        print(line)
    if not launch:
        print("noop: no eligible live receipt")
        if not a.dry_run:
            _passes_started(clone)
        return 0
    print("eligible:\n" + "\n".join(f"{k} {b}" for k, b in launch))
    if a.dry_run:
        print("dry-run: would launch the above, nothing started")
        return 0
    for key, branch in launch:
        out = run_one(clone, key, branch, a.today, env)
        print(out["line"] if "line" in out else json.dumps(out))
    if not delegate_alive(clone):
        _git(clone, "checkout", "-q", "--detach", "origin/main")
        _passes_started(clone)
    print("== supervisor done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
