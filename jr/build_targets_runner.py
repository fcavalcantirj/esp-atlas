#!/usr/bin/env python3
"""EspAtlas Jr — build-targets runner entry point (jr/build_targets_runner.py, slice 3b).

Replaces the runner-only shell wrapper around `jr/build_targets.py`. Reads thermal and tick-lock gates
from `jr/runner_gates.py`, consumes structured JSON from `jr/build_targets.py --json` (zero prose or
URL scraping), verifies the `kinds.DATA_LABEL` label via `gh pr view --json labels` with `add_label`
fallback, and sends optional room notifications when `JR_SOLVR` and `JR_ROOM` are configured.

Usage:
    python3 -I jr/build_targets_runner.py [--dry-run] [--repos N]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

REPO = Path(__file__).resolve().parent.parent
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_targets  # noqa: E402
import kinds  # noqa: E402
import runner_gates  # noqa: E402

DEFAULT_TIMEOUT_SECONDS = 900.0
DEFAULT_KILL_GRACE_SECONDS = 30.0
EXIT_TIMEOUT = 124


def _default_gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True, timeout=120)


def _run_with_timeout(
    cmd: list[str],
    *,
    timeout: float,
    grace: float,
    env: Mapping[str, str],
) -> tuple[int, str, str]:
    """Run `cmd` with a SIGTERM -> grace -> SIGKILL timeout contract returning rc 124 on timeout."""
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=dict(env),
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return proc.returncode, stdout or "", stderr or ""
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            stdout, stderr = proc.communicate(timeout=grace)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
        return EXIT_TIMEOUT, stdout or "", stderr or ""


def _short_head(repo: Path) -> str:
    try:
        p = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--short=8", "HEAD"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def _parse_timeout(env: Mapping[str, str]) -> float:
    raw = str(env.get("JR_BUILD_TARGETS_TIMEOUT") or "").strip()
    if raw:
        try:
            val = float(raw)
            if val > 0:
                return val
        except ValueError:
            pass
    return DEFAULT_TIMEOUT_SECONDS


def _write_log(log_dir_raw: str, moment: datetime, stderr: str, stdout: str) -> Path | None:
    if not log_dir_raw:
        return None
    log_dir = Path(log_dir_raw)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{moment.astimezone(timezone.utc).strftime('%Y%m%dT%H%MZ')}.log"
    parts = [p for p in (stderr.rstrip("\n"), stdout.rstrip("\n")) if p]
    log_file.write_text(("\n".join(parts) + "\n") if parts else "", encoding="utf-8")
    return log_file


def _tail_lines(text: str, lines: int = 15, width: int = 240) -> str:
    rows = [line[:width] for line in text.splitlines()[-lines:]]
    return "\n".join(rows)


def _read_pr_labels(pr_url: str, gh) -> tuple[list[str], str]:
    p = gh("pr", "view", pr_url, "--json", "labels")
    raw = (getattr(p, "stdout", "") or "").strip()
    if getattr(p, "returncode", 1) != 0 or not raw:
        return [], (getattr(p, "stderr", "") or raw or "n/a").strip()
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError:
        return [], raw
    labels = [
        str(item.get("name"))
        for item in (doc.get("labels") or [])
        if isinstance(item, dict) and item.get("name")
    ]
    return labels, raw


def _parse_result_json(stdout: str) -> dict | None:
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return None
    return doc if isinstance(doc, dict) else None


def run(
    *,
    dry_run: bool = False,
    repos: int | None = None,
    repo: Path = REPO,
    env: Mapping[str, str] | None = None,
    child_runner=None,
    gh=None,
    room_poster=None,
    script_path: Path | None = None,
    kill_grace: float = DEFAULT_KILL_GRACE_SECONDS,
    now: datetime | None = None,
    out=None,
) -> int:
    """Execute one gated build-targets run with full legacy exit-code parity."""
    cfg = dict(os.environ if env is None else env)
    stream = sys.stdout if out is None else out
    say = lambda msg: print(msg, file=stream)  # noqa: E731
    moment = datetime.now(timezone.utc) if now is None else now
    post = room_poster or (lambda msg, e: runner_gates.post_room(msg, env=e))
    run_child = child_runner or _run_with_timeout
    run_gh = gh or _default_gh

    ok_temp, _temp_mc, _limit_mc = runner_gates.check_thermal(cfg)
    if not ok_temp:
        say("jr-build-targets: skipped, SoC too hot")
        return 0

    with runner_gates.hold_lock(runner_gates.tick_lock_path(cfg)) as lock_fd:
        if lock_fd is None:
            say("jr-build-targets: tick holds the lock, skipped")
            return 0

        python_bin = str(cfg.get("JR_PYTHON") or "").strip() or sys.executable
        target_script = script_path or (repo / "jr" / "build_targets.py")
        cmd = [python_bin, "-I", str(target_script), "--json"]
        if not dry_run:
            cmd.append("--publish")
        if repos is not None:
            cmd.extend(["--repos", str(repos)])

        timeout_s = _parse_timeout(cfg)
        rc, stdout, stderr = run_child(cmd, timeout=timeout_s, grace=kill_grace, env=cfg)

        combined = "\n".join(p for p in (stderr.rstrip("\n"), stdout.rstrip("\n")) if p)
        _write_log(str(cfg.get("JR_BUILD_TARGETS_LOG_DIR") or "").strip(), moment, stderr, stdout)

        result = _parse_result_json(stdout)
        if rc != 0 or result is None:
            exit_rc = rc if rc != 0 else 1
            tail = _tail_lines(combined or "(empty output)")
            say(f"jr-build-targets FAILED rc={exit_rc}")
            if tail:
                say(tail)
            if not dry_run:
                meta = _meta_header(cfg, moment, repo)
                post(f"BUILD-TARGETS RUN FAILED rc={exit_rc} ({meta}). Log tail:\n{tail}", cfg)
            return exit_rc

        if dry_run:
            decision = {
                "action": "dry_run",
                "status": result.get("status"),
                "repos_checked": result.get("repos_checked"),
                "facts_count": result.get("facts_count"),
                "recipes": list(result.get("recipes") or []),
            }
            say(json.dumps(decision))
            return 0

        if result.get("status") == "published" and result.get("pr_url"):
            pr_url = str(result["pr_url"])
            label_name = kinds.DATA_LABEL
            labels, labels_raw = _read_pr_labels(pr_url, run_gh)
            if label_name not in labels:
                build_targets.add_label(pr_url, run_gh, label=label_name)
                labels, labels_raw = _read_pr_labels(pr_url, run_gh)
            recipes = list(result.get("recipes") or [])
            say(f"jr-build-targets: published {pr_url} ({len(recipes)} recipe(s), labels={labels})")
            meta = _meta_header(cfg, moment, repo)
            clipped_log = "\n".join(line[:240] for line in combined.splitlines())
            post(
                f"BUILD-TARGETS PR ({meta})\n"
                f"pr_url: {pr_url}\n"
                f"{clipped_log}\n"
                f"gh pr view --json labels: {labels_raw or 'n/a'}\n"
                "Please check the claims job and the jr-data-merge dry-run line on it.",
                cfg,
            )
        return 0


def _meta_header(env: Mapping[str, str], moment: datetime, repo: Path) -> str:
    parts = []
    job_label = str(env.get("JR_JOB_LABEL") or "").strip()
    if job_label:
        parts.append(job_label)
    parts.append(moment.astimezone(timezone.utc).strftime("%H:%MZ"))
    parts.append(f"main {_short_head(repo)}")
    return ", ".join(parts)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="build_targets_runner", description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="run build_targets without --publish and post nothing")
    ap.add_argument("--repos", type=int, default=None, help="override repo batch size passed to build_targets.py")
    ap.add_argument("--repo", type=Path, default=REPO, help="repository root (default: this checkout)")
    args = ap.parse_args(argv)
    return run(dry_run=args.dry_run, repos=args.repos, repo=args.repo)


if __name__ == "__main__":
    sys.exit(main())
