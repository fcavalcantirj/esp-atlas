#!/usr/bin/env python3
"""EspAtlas Jr — hourly agent-review loop (jr/review_loop.py, slice 3b).

Replaces the runner's `jr-agent-review.sh` loop:
  - takes a non-blocking exclusive lock on `$JR_REVIEW_STATE_DIR/run.lock`;
  - skips the UTC `jr-daily` window via `jr/runner_gates.py`;
  - verifies a clean review clone fast-forwarded to `origin/main`;
  - nudges the heal launcher in a transient `systemd-run --user --scope` before and after reviews;
  - loops `jr/agent_review.py once --json` within the 20-minute budget, continuing ONLY on structured
    JSON `outcome == "reviewed"` (zero prose grepping);
  - always cleans local `dasbrow/agent-review-*` branches, dispatches the canary sweep, and triggers
    post-review heal even if `once` exits non-zero.

Usage:
    python3 -I jr/review_loop.py [--dry-run] [--now 2026-11-29T16:20:00Z]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import runner_gates  # noqa: E402

DEFAULT_SLUG = "fcavalcantirj/esp-atlas"
DEFAULT_BUDGET_SECONDS = 1200.0
PRE_HEAL_SLEEP_SECONDS = 5
CANARY_WORKFLOW = "agent-review.yml"
DELEGATE_BRANCH_REF_GLOB = "refs/heads/dasbrow/agent-review-*"
STRIP_ENV_VARS = ("PYTHONPATH", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY")


def _stripped_env(cfg: Mapping[str, str]) -> dict[str, str]:
    return {k: v for k, v in cfg.items() if k not in STRIP_ENV_VARS}


def _default_run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kwargs)


def _default_heal_run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **kwargs,
    )


def _parse_budget(cfg: Mapping[str, str], override: float | None) -> float:
    if override is not None:
        return float(override)
    raw = str(cfg.get("JR_REVIEW_BUDGET_SECONDS") or "").strip()
    if raw:
        try:
            val = float(raw)
            if val > 0:
                return val
        except ValueError:
            pass
    return DEFAULT_BUDGET_SECONDS


def _parse_json_line(text: str) -> dict | None:
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return doc if isinstance(doc, dict) else None


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _trigger_heal(
    heal_cmd: str,
    *,
    dry_run: bool,
    now_utc: datetime,
    child_env: Mapping[str, str],
    heal_runner,
    say,
) -> None:
    if dry_run or not heal_cmd:
        return
    path = Path(heal_cmd)
    if not (path.is_file() and os.access(path, os.X_OK)):
        return
    stamp = now_utc.strftime("%Y%m%dT%H%M%S")
    unit = f"jr-heal-{stamp}-{random.randrange(10000, 99999)}"
    cmd = ["systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", str(path)]
    try:
        res = heal_runner(cmd, env=dict(child_env))
    except Exception:  # noqa: BLE001 — heal scope launch failure must never stop reviews
        say("heal launcher could not be started in a scope")
        return
    if getattr(res, "returncode", 1) != 0:
        say("heal launcher could not be started in a scope")


def _cleanup_delegate_branches(clone: Path, child_env: Mapping[str, str], git_runner) -> None:
    listed = git_runner(
        ["git", "-C", str(clone), "for-each-ref", "--format=%(refname:short)", DELEGATE_BRANCH_REF_GLOB],
        env=dict(child_env),
    )
    if getattr(listed, "returncode", 1) != 0:
        return
    branches = [line.strip() for line in (getattr(listed, "stdout", "") or "").splitlines() if line.strip()]
    if branches:
        git_runner(["git", "-C", str(clone), "branch", "-D", "-q", *branches], env=dict(child_env))


def run(
    *,
    dry_run: bool = False,
    env: Mapping[str, str] | None = None,
    now: datetime | None = None,
    clone: Path | None = None,
    delegate: Path | None = None,
    delegate_python: str | None = None,
    review_python: str | None = None,
    state_dir: Path | None = None,
    heal_cmd: str | None = None,
    budget_seconds: float | None = None,
    slug: str | None = None,
    once_runner=None,
    heal_runner=None,
    gh_runner=None,
    git_runner=None,
    monotonic=time.monotonic,
    sleep=time.sleep,
    out=None,
) -> int:
    """Run one hourly agent-review loop with full legacy parity."""
    cfg = dict(os.environ if env is None else env)
    stream = sys.stdout if out is None else out
    say = lambda msg: print(msg, file=stream)  # noqa: E731
    moment = (datetime.now(timezone.utc) if now is None else now).astimezone(timezone.utc)

    dry = dry_run or str(cfg.get("JR_AGENT_REVIEW_DRY_RUN") or "").strip() == "1"
    repo_slug = str(slug or cfg.get("GITHUB_REPOSITORY") or DEFAULT_SLUG).strip() or DEFAULT_SLUG
    state_root = Path(state_dir) if state_dir is not None else Path(str(cfg.get("JR_REVIEW_STATE_DIR") or "").strip())
    clone_path = Path(clone) if clone is not None else Path(str(cfg.get("JR_REVIEW_CLONE") or "").strip())
    delegate_path = str(delegate) if delegate is not None else str(cfg.get("JR_DELEGATE") or "").strip()
    dpy = str(delegate_python) if delegate_python is not None else str(cfg.get("JR_DELEGATE_PYTHON") or "").strip()
    rpy = str(review_python) if review_python is not None else str(cfg.get("JR_REVIEW_PYTHON") or "").strip()
    jpy = str(cfg.get("JR_PYTHON") or "").strip() or sys.executable
    heal = str(heal_cmd) if heal_cmd is not None else str(cfg.get("JR_HEAL_CMD") or "").strip()

    if not str(state_root) or str(state_root) == ".":
        say("ABORT: JR_REVIEW_STATE_DIR is not set")
        return 1
    if not str(clone_path) or str(clone_path) == ".":
        say("ABORT: JR_REVIEW_CLONE is not set")
        return 1
    if not delegate_path or not dpy:
        say("ABORT: JR_DELEGATE or JR_DELEGATE_PYTHON is not set")
        return 1

    state_root.mkdir(parents=True, exist_ok=True)
    say(f"== jr-agent-review {moment.strftime('%Y-%m-%dT%H:%M:%SZ')}")

    with runner_gates.hold_lock(state_root / "run.lock") as lock_fd:
        if lock_fd is None:
            say("skip: previous run still going")
            return 0

        if runner_gates.in_daily_window(moment):
            say("skip: jr-daily window")
            return 0

        child_env = _stripped_env(cfg)
        run_git = git_runner or _default_run
        run_once_cmd = once_runner or _default_run
        run_heal_cmd = heal_runner or _default_heal_run
        run_gh = gh_runner or _default_run

        # Clone preparation
        if not (clone_path / ".git").exists():
            cloned = run_git(
                ["git", "clone", "-q", f"https://github.com/{repo_slug}.git", str(clone_path)],
                env=child_env,
            )
            if getattr(cloned, "returncode", 1) != 0:
                say("ABORT: clone")
                return 1

        st = run_git(["git", "-C", str(clone_path), "status", "--porcelain"], env=child_env)
        if getattr(st, "returncode", 1) != 0 or (getattr(st, "stdout", "") or "").strip():
            say("ABORT: review clone dirty")
            for line in (getattr(st, "stdout", "") or "").splitlines()[:10]:
                say(line)
            return 1

        for git_args in (
            ["git", "-C", str(clone_path), "fetch", "-q", "origin", "main"],
            ["git", "-C", str(clone_path), "checkout", "-q", "main"],
            ["git", "-C", str(clone_path), "merge", "-q", "--ff-only", "origin/main"],
        ):
            res = run_git(git_args, env=child_env)
            if getattr(res, "returncode", 1) != 0:
                say("ABORT: main not ff")
                return 1

        review_script = clone_path / "jr" / "agent_review.py"
        if not review_script.is_file():
            head_res = run_git(["git", "-C", str(clone_path), "rev-parse", "--short", "HEAD"], env=child_env)
            short_head = (getattr(head_res, "stdout", "") or "").strip() or "unknown"
            say(f"ABORT: main {short_head} lacks jr/agent_review.py")
            return 1

        # Pre-review heal nudge
        _trigger_heal(heal, dry_run=dry, now_utc=moment, child_env=child_env, heal_runner=run_heal_cmd, say=say)
        if not dry:
            sleep(PRE_HEAL_SLEEP_SECONDS)

        # Review loop (structured JSON outcome only — zero prose grepping)
        budget = _parse_budget(cfg, budget_seconds)
        end = monotonic() + budget
        rc = 0
        while True:
            cmd = [
                jpy, "-I", str(review_script), "once", "--json",
                "--slug", repo_slug,
                "--checkout", str(clone_path),
                "--delegate", delegate_path,
                "--python", dpy,
            ]
            if rpy:
                cmd.extend(["--review-python", rpy])
            if dry:
                cmd.append("--dry-run")

            proc = run_once_cmd(cmd, env=child_env)
            rc = getattr(proc, "returncode", 1)
            stderr_text = (getattr(proc, "stderr", "") or "").rstrip("\n")
            stdout_text = (getattr(proc, "stdout", "") or "").rstrip("\n")
            if stderr_text:
                say(stderr_text)
            doc = _parse_json_line(stdout_text)
            if rc != 0:
                break
            if not isinstance(doc, dict) or doc.get("outcome") != "reviewed":
                break
            if monotonic() >= end:
                break

        # Post-loop steps always run even when `once` returned non-zero
        _cleanup_delegate_branches(clone_path, child_env, run_git)

        if not dry:
            try:
                wf = run_gh(
                    ["gh", "workflow", "run", CANARY_WORKFLOW, "--repo", repo_slug, "--ref", "main"],
                    env=child_env,
                    timeout=60,
                )
                if getattr(wf, "returncode", 1) == 0:
                    say("canary sweep dispatched")
                else:
                    say("canary sweep dispatch failed")
            except Exception:  # noqa: BLE001
                say("canary sweep dispatch failed")
            _trigger_heal(heal, dry_run=dry, now_utc=moment, child_env=child_env, heal_runner=run_heal_cmd, say=say)

        end_moment = datetime.now(timezone.utc) if now is None else moment
        say(f"rc={rc} {end_moment.strftime('%H:%M:%SZ')}")
        return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="review_loop", description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="pass --dry-run to agent_review.py once; skip heal and canary")
    ap.add_argument("--now", default=None, help="ISO-8601 timestamp override for deterministic dry runs")
    ap.add_argument("--clone", type=Path, default=None)
    ap.add_argument("--delegate", type=Path, default=None)
    ap.add_argument("--delegate-python", default=None)
    ap.add_argument("--review-python", default=None)
    ap.add_argument("--state-dir", type=Path, default=None)
    ap.add_argument("--heal-cmd", default=None)
    ap.add_argument("--budget-seconds", type=float, default=None)
    ap.add_argument("--slug", default=None)
    args = ap.parse_args(argv)
    return run(
        dry_run=args.dry_run,
        now=_parse_iso(args.now) if args.now else None,
        clone=args.clone,
        delegate=args.delegate,
        delegate_python=args.delegate_python,
        review_python=args.review_python,
        state_dir=args.state_dir,
        heal_cmd=args.heal_cmd,
        budget_seconds=args.budget_seconds,
        slug=args.slug,
    )


if __name__ == "__main__":
    sys.exit(main())
