#!/usr/bin/env python3
"""EspAtlas Jr — CI self-heal supervisor & relay (jr/heal_supervisor.py, slice 3b).

Replaces the runner's `jr-heal.sh`:
  - acquires `launcher.lock` via `jr/runner_gates.py` (inherited by detached `supervise` via `pass_fds`);
  - skips the UTC `jr-daily` window and skips when `JR_DELEGATE_LOCK` is held;
  - cleans old owned `/tmp/*venv*` and `/tmp/pytest-of-<user>/*` leftovers (> 3600 s) in live mode;
  - saves dirty-clone leftovers to `$JR_HEAL_STATE_DIR/leftover-<UTC>.patch` and restores clean `main`;
  - claims an incident via `jr/ci_watch.py claim --pr-fix` (or read-only `Store.peek_claim` in `--dry-run`);
  - validates PR-fix branches (rejecting `main`, `chores.SKIP_PREFIXES`, unsafe chars, non-40-hex heads,
    moved heads) and heal branches (`kinds.kind_of == "heal"` plus hex-prefix guard);
  - detaches `supervise` holding `launcher.lock` to run the delegate (`--no-merge --background`), save
    post-delegate leftovers, gate every push with `ci_watch.relay_problems` (including `conflict:`
    first-parent ancestor trimming), push without `--force`, verify `ls-remote == TIP`, edit PR
    descriptions when changed & `<= 60000` bytes (PR-fix), or open a PR labelled `kinds.HEAL_LABEL` +
    `kinds.REVIEW_LABEL` (never merging).

Usage:
    python3 -I jr/heal_supervisor.py [--dry-run] [--now 2026-11-29T16:20:00Z]
    python3 -I jr/heal_supervisor.py run [--dry-run] [--now ...]
    python3 -I jr/heal_supervisor.py supervise --manifest PATH [--lock-fd N]
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import chores  # noqa: E402
import ci_watch  # noqa: E402
import kinds  # noqa: E402
import runner_gates  # noqa: E402

DEFAULT_SLUG = "fcavalcantirj/esp-atlas"
STRIP_ENV_VARS = ("PYTHONPATH", "ANTHROPIC_API_KEY")
TMP_MAX_AGE_SECONDS = 3600
TMP_WARN_PERCENT = 80
MAX_PR_DESCRIPTION_BYTES = 60000
DEFAULT_POLL_INTERVAL_SECONDS = 30.0

_PR_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]+$")
_SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
_HEAL_HEX_SUFFIX_RE = re.compile(r"^[0-9a-f]+(?:-[0-9]+)?$")


def _stripped_env(cfg: Mapping[str, str]) -> dict[str, str]:
    return {k: v for k, v in cfg.items() if k not in STRIP_ENV_VARS}


def _git(clone: Path, *args: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(clone), *args], capture_output=True, text=True,
        env=dict(env) if env is not None else None,
    )


def _default_gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True, timeout=120)


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def validate_pr_fix_target(branch: str, head: str) -> str | None:
    """Return an error reason if `(branch, head)` is not a safe PR-fix target, else `None`."""
    if not branch or branch == "main" or branch.startswith(chores.SKIP_PREFIXES):
        return f"unexpected branch '{branch}'"
    if (
        not _PR_BRANCH_RE.fullmatch(branch)
        or ".." in branch
        or branch.startswith("-")
        or branch.startswith("/")
        or branch.endswith("/")
        or "//" in branch
    ):
        return f"branch name '{branch}'"
    if not _SHA40_RE.fullmatch(head or ""):
        return f"head '{head}'"
    return None


def validate_heal_branch(branch: str) -> bool:
    """Normal heal branch guard: must match `kinds.kind_of == 'heal'` AND legacy hex start `[0-9a-f]`."""
    if kinds.kind_of(branch) != "heal":
        return False
    suffix = branch[len(kinds.HEAL_PREFIX):]
    return bool(_HEAL_HEX_SUFFIX_RE.fullmatch(suffix))


def clean_tmp_leftovers(
    *,
    tmp_root: Path = Path("/tmp"),
    now_epoch: float | None = None,
    dry_run: bool = False,
    uid: int | None = None,
    username: str | None = None,
    disk_usage=shutil.disk_usage,
    out=None,
) -> int:
    """Count (and in live mode delete) owned `*venv*` and `pytest-of-<user>/*` entries older than 1 h."""
    stream = sys.stdout if out is None else out
    say = lambda msg: print(msg, file=stream)  # noqa: E731
    if not tmp_root.is_dir():
        return 0
    owner_uid = os.getuid() if uid is None else uid
    if username is None:
        try:
            username = pwd.getpwuid(owner_uid).pw_name
        except KeyError:
            username = os.environ.get("USER", "")
    epoch = time.time() if now_epoch is None else now_epoch

    candidates: list[Path] = []
    try:
        candidates.extend(tmp_root.glob("*venv*"))
    except OSError:
        pass
    if username:
        pytest_dir = tmp_root / f"pytest-of-{username}"
        if pytest_dir.is_dir():
            try:
                candidates.extend(pytest_dir.iterdir())
            except OSError:
                pass

    matched: list[Path] = []
    for entry in candidates:
        try:
            st = entry.lstat()
        except OSError:
            continue
        if st.st_uid != owner_uid:
            continue
        if (epoch - st.st_mtime) > TMP_MAX_AGE_SECONDS:
            matched.append(entry)

    if not dry_run:
        for entry in matched:
            try:
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry, ignore_errors=True)
                else:
                    entry.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            usage = disk_usage(tmp_root)
            if usage.total > 0:
                pct = int(usage.used * 100 // usage.total)
                if pct >= TMP_WARN_PERCENT:
                    say(f"WARN: /tmp is {pct}% full after cleaning")
        except OSError:
            pass
    return len(matched)


def _save_leftover_patch(clone: Path, dest: Path, env: Mapping[str, str]) -> None:
    st = _git(clone, "status", "--porcelain", "--untracked-files=normal", env=env)
    diff = _git(clone, "diff", "HEAD", env=env)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text((st.stdout or "") + (diff.stdout or ""), encoding="utf-8")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError as exc:
        return exc.errno != errno.ESRCH


def _wait_for_pid(pid: int, interval: float = DEFAULT_POLL_INTERVAL_SECONDS) -> None:
    while _pid_alive(pid):
        time.sleep(interval)


def _default_spawner(cmd: list[str], *, lock_fd: int, env: Mapping[str, str], log_path: Path | None) -> int:
    log_fh = None
    try:
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_fh = open(log_path, "a", encoding="utf-8")
            stdout_dest = log_fh
        else:
            stdout_dest = subprocess.DEVNULL
        proc = subprocess.Popen(
            cmd,
            start_new_session=True,
            pass_fds=(lock_fd,),
            stdin=subprocess.DEVNULL,
            stdout=stdout_dest,
            stderr=subprocess.STDOUT,
            env=dict(env),
        )
        return proc.pid
    finally:
        if log_fh is not None:
            log_fh.close()
        runner_gates.release_lock(lock_fd)


def _build_task_prompt(
    clone: Path,
    main_sha: str,
    *,
    incident_path: Path,
    tgt: str,
    prn: str,
    start: str,
    body_path: Path,
    prd_path: Path | None,
    review_python: str,
    run_dir: Path,
    env: Mapping[str, str],
) -> str:
    prompt_res = _git(clone, "show", f"{main_sha}:docs/ops/HEAL-PROMPT.md", env=env)
    base_prompt = prompt_res.stdout if prompt_res.returncode == 0 else ""
    pr_note = f", a fast-forward of {start}: the open PR #{prn}, no new PR" if prn else ""
    lines = [
        base_prompt.rstrip("\n"),
        "",
        "## This run (launcher-supplied)",
        f"INCIDENT={incident_path}",
        (
            f"BRANCH={tgt} (the relay pushes YOUR commits to this name{pr_note}; "
            "you work on the branch the tool checked out for you, do not create or switch branches)"
        ),
        f"BODY={body_path}",
    ]
    if prd_path is not None and prn:
        lines.append(
            f"PR_DESCRIPTION={prd_path} (the description of PR #{prn} as it is now. When a finding is about "
            "the description, correct it IN THIS FILE: the relay replaces the PR description with it after your "
            "push. With no code to change, commit with --allow-empty so the PR gets a new head and is reviewed again.)"
        )
    lines.append(
        f"PYTHON={review_python} (pytest and the test dependencies CI installs are in it. Run every test with it; "
        f"do NOT create a virtualenv and do NOT write under /tmp: scratch files go in {run_dir / 'scratch'})"
    )
    lines.append("Read INCIDENT first. Write the PR body to BODY (outside the repository), never commit it.")
    return "\n".join(lines) + "\n"


def _ls_remote_head(clone: Path, branch: str, env: Mapping[str, str] | None = None) -> str:
    res = _git(clone, "ls-remote", "--heads", "origin", "--", f"refs/heads/{branch}", env=env)
    if res.returncode != 0 or not res.stdout.strip():
        return ""
    return res.stdout.strip().splitlines()[0].split("\t", 1)[0].strip()


def _dispatch_flags_from_origin(clone: Path, cfg: Mapping[str, str], child_env: Mapping[str, str]) -> tuple[bool, bool]:
    """Evaluate `stall_dispatch` and `pr_fix_dispatch` from `origin/main:jr/autonomy.json` (read-only)."""
    shown = _git(clone, "show", "origin/main:jr/autonomy.json", env=child_env)
    if shown.returncode == 0:
        try:
            doc = json.loads(shown.stdout)
        except json.JSONDecodeError:
            doc = None
        if isinstance(doc, dict):
            stall_on = (
                doc.get(ci_watch.STALL_FLAG) is True
                and str(cfg.get(ci_watch.STALL_VARIABLE, "1")).strip() != "0"
            )
            pr_fix_on = (
                doc.get(ci_watch.PR_FIX_FLAG) is True
                and str(cfg.get(ci_watch.PR_FIX_VARIABLE, "1")).strip() != "0"
            )
            return stall_on, pr_fix_on
    autonomy_path = clone / "jr" / "autonomy.json"
    return (
        ci_watch.stall_dispatch_allowed(autonomy_path, cfg),
        ci_watch.pr_fix_dispatch_allowed(autonomy_path, cfg),
    )


def _corrected_description(prd: Path, prd_orig: Path) -> tuple[bytes | None, str]:
    """The corrected description's bytes when they replace the PR's, else None, and why a file could not be read.

    One bounded read of each file: the size check (1..MAX_PR_DESCRIPTION_BYTES), the change check (not the snapshot's
    bytes) and the payload all use these same bytes, so a file that changes between them is never sent unchecked.
    `(None, "")`: nothing to replace (no file, empty, over the cap, unchanged). `(None, why)`: a file cannot be read.
    """
    def head(path: Path) -> bytes:
        with path.open("rb") as fh:
            return fh.read(MAX_PR_DESCRIPTION_BYTES + 1)

    try:                                   # every filesystem touch: `is_file` itself raises EACCES on 3.11-3.13
        if not prd.is_file():
            return None, ""
        new = head(prd)
        old = head(prd_orig) if prd_orig.is_file() else None
    except OSError as e:
        return None, f"{Path(e.filename).name if e.filename else prd.name}: {e}"
    if not new or len(new) > MAX_PR_DESCRIPTION_BYTES or new == old:
        return None, ""
    return new, ""


def relay_result(
    *, clone: Path, run_dir: Path, incident: dict, main_sha: str, prn: str, tgt: str, hbr: str,
    start: str, slug: str, verdict: str, dbr: str, reason: str, gh=None, room_poster=None,
    env: Mapping[str, str] | None = None, now: datetime | None = None, out=None,
) -> int:
    """Validate and relay the delegate's commits: `ci_watch.relay_problems`, no-force push, PR comment/create."""
    cfg = dict(os.environ if env is None else env)
    child_env = _stripped_env(cfg)
    stream = sys.stdout if out is None else out
    say = lambda msg: print(msg, file=stream)  # noqa: E731
    post = room_poster or (lambda msg, e: runner_gates.post_room(msg, env=e))
    run_gh = gh or _default_gh
    moment = (datetime.now(timezone.utc) if now is None else now).astimezone(timezone.utc)
    hhmm = moment.strftime("%H:%MZ")
    inc_id = str(incident["id"])
    body_path = run_dir / "BODY.md"

    # Save any post-delegate uncommitted leftovers before switching back to main
    dirty = _git(clone, "status", "--porcelain", "--untracked-files=normal", env=child_env)
    if dirty.stdout.strip():
        leftover = run_dir / "leftover.patch"
        _save_leftover_patch(clone, leftover, child_env)
        say(f"-- delegate left uncommitted work for {inc_id}: saved to {leftover}, discarded")
        _git(clone, "reset", "-q", "--hard", env=child_env)
        _git(clone, "clean", "-qfd", env=child_env)
    _git(clone, "checkout", "-q", "-f", "main", env=child_env)

    tip = ""
    if dbr:
        rev = _git(clone, "rev-parse", "-q", "--verify", f"refs/heads/{dbr}", env=child_env)
        if rev.returncode == 0:
            tip = rev.stdout.strip()

    if not tip or tip == start:
        summary = ""
        if body_path.is_file():
            summary = body_path.read_text(encoding="utf-8", errors="replace")[:1200].replace("\n", " ").strip()
        post(
            f"HEAL NO-CHANGE {inc_id} (executor launcher, {hhmm}) delegate verdict {verdict} ({reason}), "
            f"no commit on top of main {main_sha}. Findings: {summary or 'none written'}. "
            "Incident stays dispatched for a human/agent (stalls after 4 h, never retried automatically).",
            cfg,
        )
        return 0

    if prn:
        anc = _git(clone, "merge-base", "--is-ancestor", start, tip, env=child_env)
        if anc.returncode != 0:
            post(f"HEAL DEFER {inc_id}: {tip} is not a fast-forward of #{prn} head {start}; not pushed.", cfg)
            return 1
    else:
        mb = _git(clone, "merge-base", "--all", "origin/main", tip, env=child_env)
        bases = [line for line in (mb.stdout or "").splitlines() if line.strip()]
        if len(bases) != 1:
            post(f"HEAL DEFER {inc_id}: {dbr} has {len(bases)} merge-bases with origin/main; not pushed.", cfg)
            return 1

    kind_prefix = str(((incident.get("context") or {}).get("check")) or "").split(":")[0]
    if (not body_path.is_file() or body_path.stat().st_size == 0) and kind_prefix == "conflict" and prn:
        body_path.write_text(
            f"## Conflict with main resolved (incident {inc_id})\n\n"
            f"The delegate ended with verdict {verdict} before writing a summary. "
            "The relay pushes only what passes its check: the merge of main and its conflict resolution.\n",
            encoding="utf-8",
        )
    if not body_path.is_file() or body_path.stat().st_size == 0:
        post(f"HEAL DEFER {inc_id}: delegate wrote no PR body at TIP {tip}; not pushed.", cfg)
        return 1

    body_text = body_path.read_text(encoding="utf-8")
    if prn:
        problems = ci_watch.relay_problems(clone, start, tip, body_text, pr_fix=True)
        if problems and kind_prefix == "conflict":
            revs = _git(clone, "rev-list", "--first-parent", f"{start}..{tip}", env=child_env)
            ancestors = [line.strip() for line in (revs.stdout or "").splitlines() if line.strip()][1:]
            for cand in ancestors:
                if not ci_watch.relay_problems(clone, start, cand, body_text, pr_fix=True):
                    why = "; ".join(f"REFUSED: {p}" for p in problems)[:300]
                    say(f"-- trimmed {inc_id}: tip {tip} refused ({why}); pushing its ancestor {cand}, which passes")
                    with open(body_path, "a", encoding="utf-8") as bf:
                        bf.write(
                            "\n\n---\n"
                            f"Relay note: only the merge and its conflict resolution were pushed ({cand}). "
                            f"Later commits of this run were refused by the relay check and are NOT on the branch: {why}\n"
                        )
                    tip = cand
                    problems = []
                    break
    else:
        problems = ci_watch.relay_problems(clone, "origin/main", tip, body_text, pr_fix=False)

    if problems:
        why_all = "; ".join(f"REFUSED: {p}" for p in problems)[:900]
        post(
            f"HEAL REFUSED {inc_id} (relay-check) at TIP {tip}: {why_all} "
            "Not pushed; incident stays dispatched.",
            cfg,
        )
        return 1

    # No-force check: remote tip, if present, must be an ancestor of TIP
    rtip = _ls_remote_head(clone, tgt, env=child_env)
    if rtip:
        is_anc = _git(clone, "merge-base", "--is-ancestor", rtip, tip, env=child_env)
        if is_anc.returncode != 0:
            post(f"HEAL DEFER {inc_id}: origin/{tgt} ({rtip}) is not an ancestor of {tip}; no force push.", cfg)
            return 1

    pushed = _git(clone, "push", "-q", "origin", f"{tip}:refs/heads/{tgt}", env=child_env)
    if pushed.returncode != 0:
        post(f"HEAL DEFER {inc_id}: push of {tip} failed.", cfg)
        return 1
    if _ls_remote_head(clone, tgt, env=child_env) != tip:
        post(f"HEAL DEFER {inc_id}: ls-remote != {tip} after push.", cfg)
        return 1

    if prn:
        prd = run_dir / "PR-DESCRIPTION.md"
        prd_orig = run_dir / "PR-DESCRIPTION.orig.md"
        corrected, unreadable = _corrected_description(prd, prd_orig)
        if corrected is not None or unreadable:
            # The REST endpoint, never `gh pr edit`: the runner's gh 2.46 (Debian) has pr edit read the PR's projectCards,
            # which GitHub now refuses ("Projects (classic) is being deprecated"): 6 of 6 replacements failed
            # 2026-12-04..15, so a review finding on the description alone came back at every try.
            # the bytes the guard compared, decoded strictly as is (read_text would turn \r\n into \n; errors="replace"
            # would send U+FFFD for text the file never held); the payload is a fresh file (mkstemp: O_EXCL, never
            # follows a symlink planted at a fixed name onto BODY.md). Bytes that are not UTF-8 or a payload that
            # cannot be written are a refused replacement like any other: the comment and the HEAL PUSH post still follow
            # A file that cannot be read is a refused replacement too.
            if unreadable:
                edit_res = subprocess.CompletedProcess((), 1, "", unreadable)
            else:
                try:
                    text = corrected.decode("utf-8")
                except UnicodeDecodeError as e:
                    edit_res = subprocess.CompletedProcess((), 1, "", f"{prd.name} is not UTF-8: {e}")
                else:
                    try:
                        fd, payload = tempfile.mkstemp(prefix="PR-DESCRIPTION.", suffix=".json", dir=run_dir)
                        with os.fdopen(fd, "w", encoding="utf-8") as pf:
                            pf.write(json.dumps({"body": text}))
                    except OSError as e:
                        edit_res = subprocess.CompletedProcess((), 1, "", f"payload PR-DESCRIPTION.*.json: {e}")
                    else:
                        edit_res = run_gh("api", "-X", "PATCH", f"repos/{slug}/pulls/{prn}", "--input", payload)
            if getattr(edit_res, "returncode", 1) == 0:
                with open(body_path, "a", encoding="utf-8") as bf:
                    bf.write(
                        "\n\n---\n"
                        "Relay note: the PR description was replaced with the corrected one this run wrote.\n"
                    )
                say(f"-- description of #{prn} replaced")
            else:
                why = (str(getattr(edit_res, "stderr", "") or "").strip().splitlines() or ["no error text"])[-1][:200]
                say(f"-- description of #{prn} could not be replaced: {why}")
        run_gh("pr", "comment", str(prn), "-R", slug, "--body-file", str(body_path))
        post(
            f"HEAL PUSH {inc_id} (executor launcher, {hhmm}) #{prn} {tgt} fast-forwarded {start} -> {tip} "
            f"(relay-check --pr-fix clean, ls-remote == TIP). Delegate verdict {verdict}. "
            "The agent review judges the new head.",
            cfg,
        )
        say(f"== relay done {inc_id} #{prn} {tip} {moment.strftime('%H:%M:%SZ')}")
        return 0

    heal_color = chores.REQUIRED_LABELS.get(kinds.HEAL_LABEL, "D93F0B")
    run_gh(
        "label", "create", kinds.HEAL_LABEL, "-R", slug,
        "--color", heal_color,
        "--description", "Jr self-heal: delegate fix for a CI incident; independent exact-head review, never auto-merged",
    )
    title = f"fix(ci): heal incident {inc_id}"
    create_res = run_gh(
        "pr", "create", "-R", slug,
        "--base", "main",
        "--head", hbr,
        "--title", title,
        "--body-file", str(body_path),
        "--label", kinds.HEAL_LABEL,
        "--label", kinds.REVIEW_LABEL,
    )
    combined_pr = ((getattr(create_res, "stdout", "") or "") + "\n" + (getattr(create_res, "stderr", "") or "")).strip()
    pr_url = combined_pr.splitlines()[-1].strip() if combined_pr else ""
    if getattr(create_res, "returncode", 1) != 0 or not pr_url.startswith("https://"):
        post(
            f"HEAL DEFER {inc_id}: pushed {hbr} at {tip} but PR create failed: {combined_pr[:300]}",
            cfg,
        )
        return 1
    post(
        f"HEAL PR {inc_id} (executor launcher, {hhmm}) {pr_url} at exact head {tip} "
        f"(relay-check clean, pushed no-force, ls-remote == TIP). Delegate verdict {verdict}. "
        f"Labels {kinds.HEAL_LABEL} + {kinds.REVIEW_LABEL}, auto-merge off. "
        "REVIEW REQUESTED at that head by a non-author; the tick resolves the incident once the check is green "
        "on main and the next tick PR.",
        cfg,
    )
    say(f"== relay done {inc_id} {pr_url} {tip} {moment.strftime('%H:%M:%SZ')}")
    return 0


def delegate_cmd(manifest: Mapping, inc_id: str, task: str) -> list[str]:
    """The coding delegate through jr/model_lanes.py: OpenAI first, the Claude delegate with these exact arguments on a
    provider failure (SPEC-model-providers.md, amendment 2026-11-30). `lanes_python` (JR_LANES_PYTHON) has
    jr/requirements-agents.txt; without it, the delegate's own interpreter."""
    py = str(manifest.get("lanes_python") or manifest["delegate_python"])
    return [py, str(Path(__file__).resolve().parent / "model_lanes.py"), "delegate",
            "--fallback-python", str(manifest["delegate_python"]), "--fallback-delegate", str(manifest["delegate"]), "--",
            "--repo", str(manifest["clone"]), "--no-merge", "--background", "--message", f"jr-heal incident {inc_id}",
            "--task", task]


def supervise_run(
    manifest: dict, *, delegate_launcher=None, wait_fn=None, gh=None, room_poster=None,
    env: Mapping[str, str] | None = None, now: datetime | None = None, out=None,
) -> int:
    """Detached supervisor body: snapshot PR description, run delegate, wait, then relay."""
    cfg = dict(os.environ if env is None else env)
    child_env = _stripped_env(cfg)
    stream = sys.stdout if out is None else out
    say = lambda msg: print(msg, file=stream)  # noqa: E731
    post = room_poster or (lambda msg, e: runner_gates.post_room(msg, env=e))
    run_gh = gh or _default_gh
    launch = delegate_launcher or (lambda cmd, **kw: subprocess.run(cmd, capture_output=True, text=True, **kw))
    poll_interval = float(manifest.get("poll_interval") or DEFAULT_POLL_INTERVAL_SECONDS)
    waiter = wait_fn or (lambda pid: _wait_for_pid(pid, interval=poll_interval))

    clone = Path(manifest["clone"])
    run_dir = Path(manifest["run_dir"])
    inc_path = Path(manifest["incident_path"])
    incident = json.loads(inc_path.read_text(encoding="utf-8"))
    inc_id = str(manifest["id"])
    prn = str(manifest.get("prn") or "")
    tgt = str(manifest["tgt"])
    hbr = str(manifest["hbr"])
    start = str(manifest["start"])
    main_sha = str(manifest["main"])
    slug = str(manifest.get("slug") or DEFAULT_SLUG)
    body_path = run_dir / "BODY.md"

    prd_path: Path | None = None
    if prn:
        prd_path = run_dir / "PR-DESCRIPTION.md"
        orig_path = run_dir / "PR-DESCRIPTION.orig.md"
        view = run_gh("pr", "view", prn, "-R", slug, "--json", "body", "--jq", ".body")
        desc = view.stdout if getattr(view, "returncode", 1) == 0 else ""
        prd_path.write_text(desc, encoding="utf-8")
        orig_path.write_text(desc, encoding="utf-8")

    task = _build_task_prompt(
        clone, main_sha, incident_path=inc_path, tgt=tgt, prn=prn, start=start, body_path=body_path,
        prd_path=prd_path, review_python=str(manifest.get("review_python") or "python3"), run_dir=run_dir, env=child_env,
    )
    moment = (datetime.now(timezone.utc) if now is None else now).astimezone(timezone.utc)
    say(f"-- launch delegate for {inc_id} {moment.strftime('%H:%M:%SZ')}")
    res = launch(delegate_cmd(manifest, inc_id, task), env=child_env)
    raw_out = (getattr(res, "stdout", "") or "").strip()
    if raw_out:
        say(raw_out)
    parsed = runner_gates.last_json_object(raw_out) or {}
    pid_raw = parsed.get("pid")
    dlog = str(parsed.get("log") or "")
    if not pid_raw:
        flat = raw_out.replace("\n", " ")[:300]
        post(
            f"HEAL DEFER {inc_id}: delegate did not launch: {flat}. "
            "Incident stays dispatched; stalls after 4 h (never retried automatically).",
            cfg,
        )
        return 1

    waiter(int(pid_raw))
    v_obj: dict = {}
    if dlog and Path(dlog).is_file():
        v_obj = runner_gates.last_json_object(Path(dlog).read_text(encoding="utf-8", errors="replace")) or {}
    verdict = str(v_obj.get("verdict") or "?")
    dbr = str(v_obj.get("branch") or "")
    reason = str(v_obj.get("reason") or "").replace(" ", "_")[:120]
    say(f"-- verdict {inc_id}: {verdict} {dbr} {reason}")

    return relay_result(
        clone=clone, run_dir=run_dir, incident=incident, main_sha=main_sha, prn=prn, tgt=tgt, hbr=hbr,
        start=start, slug=slug, verdict=verdict, dbr=dbr, reason=reason, gh=run_gh, room_poster=post,
        env=cfg, now=now, out=stream,
    )


def run(
    *, dry_run: bool = False, env: Mapping[str, str] | None = None, now: datetime | None = None,
    tmp_root: Path = Path("/tmp"), spawner=None, poll_interval: float = DEFAULT_POLL_INTERVAL_SECONDS, out=None,
) -> int:
    """Pre-claim gates, claim (or read-only peek), target validation, and detached supervisor launch."""
    cfg = dict(os.environ if env is None else env)
    child_env = _stripped_env(cfg)
    stream = sys.stdout if out is None else out
    say = lambda msg: print(msg, file=stream)  # noqa: E731
    moment = (datetime.now(timezone.utc) if now is None else now).astimezone(timezone.utc)
    now_iso = moment.isoformat()

    dry = dry_run or str(cfg.get("JR_HEAL_DRY_RUN") or "").strip() == "1"
    state_dir_raw = str(cfg.get("JR_HEAL_STATE_DIR") or "").strip()
    clone_raw = str(cfg.get("JR_HEAL_CLONE") or "").strip()
    delegate_raw = str(cfg.get("JR_DELEGATE") or "").strip()
    dpy = str(cfg.get("JR_DELEGATE_PYTHON") or "").strip()
    dlock_raw = str(cfg.get("JR_DELEGATE_LOCK") or "").strip()
    rpy = str(cfg.get("JR_REVIEW_PYTHON") or "").strip() or "python3"
    jpy = str(cfg.get("JR_PYTHON") or "").strip() or sys.executable
    heal_state = Path(str(cfg.get("JR_HEAL_STATE") or "").strip() or str(ci_watch.DEFAULT_STATE))
    slug = str(cfg.get("GITHUB_REPOSITORY") or DEFAULT_SLUG).strip() or DEFAULT_SLUG

    if not state_dir_raw:
        say("ABORT: JR_HEAL_STATE_DIR is not set")
        return 1
    state_dir = Path(state_dir_raw)
    state_dir.mkdir(parents=True, exist_ok=True)

    lock_fd = runner_gates.try_lock(state_dir / "launcher.lock")
    if lock_fd is None:
        return 0  # silent exit 0 when another launcher/supervisor holds the lock

    handed_off = False
    try:
        say(f"== jr-heal {moment.strftime('%Y-%m-%dT%H:%M:%SZ')} dry={'1' if dry else '0'}")

        if runner_gates.in_daily_window(moment):
            say("skip: jr-daily window")
            return 0

        if dlock_raw and runner_gates.is_locked(Path(dlock_raw)):
            say("skip: delegate busy")
            return 0

        tmp_candidates = clean_tmp_leftovers(tmp_root=tmp_root, dry_run=dry, out=stream)

        clone = Path(clone_raw) if clone_raw else Path("")
        if not clone_raw or not clone.is_dir() or not (clone / ".git").exists():
            say("ABORT: no heal clone")
            return 1

        # Review BLOCK of #2222: checked before anything is claimed (and in a dry run too), so a missing delegate
        # never leaves an incident marked dispatched with nothing working on it.
        if not delegate_raw or not dpy:
            say("ABORT: JR_DELEGATE or JR_DELEGATE_PYTHON is not set")
            return 1

        dirty_res = _git(clone, "status", "--porcelain", "--untracked-files=normal", env=child_env)
        clone_dirty = bool((dirty_res.stdout or "").strip())
        if clone_dirty:
            if dry:
                say("dry-run: clone is dirty (not modified)")
            else:
                stamp = moment.strftime("%Y%m%dT%H%M%SZ")
                left_patch = state_dir / f"leftover-{stamp}.patch"
                _save_leftover_patch(clone, left_patch, child_env)
                say(f"clone dirty: leftovers saved to {left_patch}, cleaning")
                _git(clone, "checkout", "-q", "-f", "main", env=child_env)
                _git(clone, "reset", "-q", "--hard", env=child_env)
                _git(clone, "clean", "-qfd", env=child_env)
                still_dirty = _git(clone, "status", "--porcelain", "--untracked-files=normal", env=child_env)
                if (still_dirty.stdout or "").strip():
                    say("ABORT: heal clone still dirty after cleaning")
                    say(still_dirty.stdout.rstrip("\n"))
                    return 1

        fetched = _git(clone, "fetch", "-q", "origin", "main", env=child_env)
        if fetched.returncode != 0:
            say("ABORT: fetch failed")
            return 1

        if dry:
            rev = _git(clone, "rev-parse", "origin/main", env=child_env)
            if rev.returncode != 0:
                say("ABORT: main not ff to origin/main")
                return 1
            main_sha = rev.stdout.strip()
            has_cw = _git(clone, "cat-file", "-e", "origin/main:jr/ci_watch.py", env=child_env).returncode == 0
            has_hp = _git(clone, "cat-file", "-e", "origin/main:docs/ops/HEAL-PROMPT.md", env=child_env).returncode == 0
            if not (has_cw and has_hp):
                say(f"ABORT: main {main_sha} lacks ci_watch/HEAL-PROMPT")
                return 1
        else:
            co = _git(clone, "checkout", "-q", "main", env=child_env)
            ff = _git(clone, "merge", "-q", "--ff-only", "origin/main", env=child_env)
            if co.returncode != 0 or ff.returncode != 0:
                say("ABORT: main not ff to origin/main")
                return 1
            main_sha = _git(clone, "rev-parse", "HEAD", env=child_env).stdout.strip()
            if not ((clone / "jr" / "ci_watch.py").is_file() and (clone / "docs" / "ops" / "HEAL-PROMPT.md").is_file()):
                say(f"ABORT: main {main_sha} lacks ci_watch/HEAL-PROMPT")
                return 1

        run_dir: Path | None = None
        inc_path: Path | None = None
        if dry:
            allow_stall, allow_pr_fix = _dispatch_flags_from_origin(clone, cfg, child_env)
            try:
                rec = ci_watch.Store(heal_state).peek_claim(
                    now_iso, allow_stall=allow_stall, allow_pr_fix=allow_pr_fix
                )
            except ci_watch.StoreError as exc:
                say(f"ABORT: store unreadable: {exc}")
                return 1
            if rec is None:
                say(json.dumps({
                    "action": "noop",
                    "dry_run": True,
                    "clone_dirty": clone_dirty,
                    "tmp_candidates": tmp_candidates,
                }))
                say("noop: nothing to claim")
                say("dry-run: nothing claimed")
                return 0
        else:
            stamp = moment.strftime("%Y%m%dT%H%M%SZ")
            run_dir = state_dir / f"run-{stamp}"
            run_dir.mkdir(parents=True, exist_ok=True)
            inc_path = run_dir / "incident.json"
            claim_res = subprocess.run(
                [jpy, "-I", "-B", str(clone / "jr" / "ci_watch.py"), "claim", "--pr-fix", "--state", str(heal_state)],
                capture_output=True,
                text=True,
                env=child_env,
            )
            if claim_res.returncode == 3:
                shutil.rmtree(run_dir, ignore_errors=True)
                say("noop: nothing to claim")
                return 0
            if claim_res.returncode != 0:
                say(f"ABORT: claim rc={claim_res.returncode}")
                if claim_res.stdout:
                    say(claim_res.stdout.rstrip("\n"))
                if claim_res.stderr:
                    say(claim_res.stderr.rstrip("\n"))
                return 1
            inc_path.write_text(claim_res.stdout, encoding="utf-8")
            rec = json.loads(claim_res.stdout)

        inc_id = str(rec["id"])
        hbr = str(rec["branch"])
        ev = (rec.get("context") or {}).get("evidence") or {}
        prn = str(ev.get("pr") or "") if ci_watch.is_pr_fix(rec) else ""

        if prn:
            prb = str(ev.get("pr_branch") or "")
            prh = str(ev.get("pr_head") or "")
            err = validate_pr_fix_target(prb, prh)
            if err is not None:
                say(f"ABORT: PR-fix {inc_id} {err}")
                return 1
            if dry:
                remote_head = _ls_remote_head(clone, prb, env=child_env)
                if not remote_head:
                    say(f"ABORT: fetch {prb}")
                    return 1
                if remote_head != prh:
                    say(json.dumps({
                        "action": "defer",
                        "dry_run": True,
                        "incident_id": inc_id,
                        "mode": "pr_fix",
                        "target": prb,
                        "pr": int(prn),
                        "expected_head": prh,
                        "remote_head": remote_head,
                    }))
                    say(f"DEFER {inc_id}: #{prn} moved past {prh}; the next chores pass re-records")
                    say("dry-run: nothing claimed")
                    return 0
            else:
                f_pr = _git(clone, "fetch", "-q", "origin", f"refs/heads/{prb}", env=child_env)
                if f_pr.returncode != 0:
                    say(f"ABORT: fetch {prb}")
                    return 1
                fetched_head = _git(clone, "rev-parse", "FETCH_HEAD", env=child_env).stdout.strip()
                if fetched_head != prh:
                    say(f"DEFER {inc_id}: #{prn} moved past {prh}; the next chores pass re-records")
                    return 0
                co_pr = _git(clone, "checkout", "-q", "--detach", prh, env=child_env)
                if co_pr.returncode != 0:
                    say(f"ABORT: checkout {prh}")
                    return 1
            tgt, start, mode = prb, prh, "pr_fix"
        else:
            if not validate_heal_branch(hbr):
                say(f"ABORT: unexpected branch '{hbr}'")
                return 1
            tgt, start, mode = hbr, main_sha, "heal"

        if dry:
            say(json.dumps({
                "action": "would_claim",
                "dry_run": True,
                "incident_id": inc_id,
                "mode": mode,
                "target": tgt,
                "start": start,
                "pr": int(prn) if prn else None,
                "clone_dirty": clone_dirty,
                "tmp_candidates": tmp_candidates,
            }))
            say("dry-run: nothing claimed")
            return 0

        pr_suffix = f", PR #{prn}" if prn else ""
        say(f"claimed {inc_id} -> {tgt} (start {start}{pr_suffix})")

        assert run_dir is not None and inc_path is not None
        manifest_path = run_dir / "supervisor.json"
        log_path = state_dir / f"{moment.strftime('%Y-%m-%d')}.log"
        manifest = {
            "clone": str(clone), "delegate": delegate_raw, "delegate_python": dpy, "review_python": rpy,
            "lanes_python": str(cfg.get("JR_LANES_PYTHON") or "").strip(),
            "python": jpy, "slug": slug, "run_dir": str(run_dir), "id": inc_id, "hbr": hbr, "main": main_sha,
            "prn": prn, "tgt": tgt, "start": start, "incident_path": str(inc_path), "poll_interval": poll_interval,
        }
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        # Review BLOCK of #2222: the supervisor holds the relay gate, so it runs THIS launcher's file (main's code,
        # from Jr's own clone), never the heal clone's copy, which PR-fix mode checks out at the PR's head.
        sup_script = Path(__file__).resolve()
        sup_cmd = [jpy, "-I", "-B", str(sup_script), "supervise", "--manifest", str(manifest_path), "--lock-fd", str(lock_fd)]
        spawn = spawner or _default_spawner
        pid = spawn(sup_cmd, lock_fd=lock_fd, env=child_env, log_path=log_path)
        handed_off = True
        say(f"supervisor pid {pid}")
        return 0
    finally:
        if not handed_off:
            runner_gates.release_lock(lock_fd)


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] not in ("run", "supervise", "-h", "--help"):
        raw_argv = ["run", *raw_argv]
    elif not raw_argv:
        raw_argv = ["run"]

    ap = argparse.ArgumentParser(prog="heal_supervisor", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="run pre-claim gates, claim (or read-only peek), and detach supervisor")
    run_p.add_argument("--dry-run", action="store_true", help="strictly read-only preview via ci_watch.Store.peek_claim")
    run_p.add_argument("--now", default=None, help="ISO-8601 timestamp override for deterministic dry runs")
    run_p.add_argument("--tmp-root", type=Path, default=Path("/tmp"))

    sup_p = sub.add_parser("supervise", help="detached supervisor body (invoked by `run`)")
    sup_p.add_argument("--manifest", type=Path, required=True)
    sup_p.add_argument("--lock-fd", type=int, default=None)

    args = ap.parse_args(raw_argv)
    if args.cmd == "supervise":
        try:
            manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
            return supervise_run(manifest)
        finally:
            runner_gates.release_lock(args.lock_fd)
    return run(
        dry_run=args.dry_run,
        now=_parse_iso(args.now) if args.now else None,
        tmp_root=args.tmp_root,
    )


if __name__ == "__main__":
    sys.exit(main())
