"""Trusted gates run from the `jr-trusted` tag (Jr autonomy slice 4, PR 2, 2026-11-30).

(a) A behavioural RED: a PR that changes a module a gate imports changes that gate when the job runs the PR's own
    checkout (today's quotes / receipt-guard form); run from trusted/ with `-I`, the PR's module is never loaded.
(b) The workflow contract: every gate invocation is `python3 -I trusted/<gate>`, in a job that first checks the tag
    exists and then checks it out into trusted/; no gate job checks out the default branch into trusted/.
(c) Fail closed: the tag check, run exactly as the workflow writes it, fails with a message when the tag is missing."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import trusted_closure as tc

REPO = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((REPO / ".github" / "workflows").glob("*.yml"))
GATE_RUN = re.compile(r"python3?\s+(?:-I\s+)?((?:trusted/)?(?:" + "|".join(re.escape(g) for g in tc.GATES) + r"))\b")


def _jobs():
    for wf in WORKFLOWS:
        for name, job in (yaml.safe_load(wf.read_text(encoding="utf-8")).get("jobs") or {}).items():
            yield wf.name, name, job.get("steps") or []


def _gate_jobs():
    for wf, name, steps in _jobs():
        runs = [(i, s, m) for i, s in enumerate(steps) for m in GATE_RUN.finditer(s.get("run") or "")]
        if runs:
            yield wf, name, steps, runs


# --- (b) the contract --------------------------------------------------------------------------------------------
def test_every_gate_runs_isolated_from_the_tag_checkout_after_the_tag_check():
    problems, seen = [], set()
    for wf, name, steps, runs in _gate_jobs():
        checks = [i for i, s in enumerate(steps) if "git ls-remote --exit-code" in (s.get("run") or "")
                  and "refs/tags/jr-trusted" in (s.get("run") or "")]
        tag_checkouts = [i for i, s in enumerate(steps) if str(s.get("uses", "")).startswith("actions/checkout")
                         and (s.get("with") or {}).get("ref") == "refs/tags/jr-trusted"
                         and (s.get("with") or {}).get("path") == "trusted"]
        for i, s in enumerate(steps):
            w = s.get("with") or {}
            if str(s.get("uses", "")).startswith("actions/checkout") and w.get("path") == "trusted" \
                    and w.get("ref") != "refs/tags/jr-trusted":
                problems.append(f"{wf}:{name}: trusted/ checked out from {w.get('ref')!r}, not the tag")
        for i, s, m in runs:
            seen.add(m.group(1).removeprefix("trusted/"))
            if not re.search(r"python3?\s+-I\s+trusted/", m.group(0)):
                problems.append(f"{wf}:{name}: `{m.group(0)}` is not `python3 -I trusted/...`")
            if not checks or not tag_checkouts or not (checks[0] < tag_checkouts[0] < i):
                problems.append(f"{wf}:{name}: `{m.group(0)}` runs without the tag check, then the tag checkout, before it")
    assert problems == []
    assert seen == set(tc.GATES)                    # every gate is run somewhere, and only from the tag


# --- (c) fail closed ---------------------------------------------------------------------------------------------
def _tag_check_snippet() -> str:
    for _wf, _name, steps, _runs in _gate_jobs():
        for s in steps:
            if "git ls-remote --exit-code" in (s.get("run") or ""):
                return s["run"]
    raise AssertionError("no tag check step")


def _git(cwd, *a):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=cwd, check=True,
                          capture_output=True, text=True)


def test_a_missing_tag_fails_the_job_with_a_message_and_a_present_tag_passes(tmp_path):
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    _git(tmp_path, "init", "-q", "-b", "main", str(work))
    (work / "f").write_text("x")
    _git(work, "add", "f")
    _git(work, "commit", "-qm", "c")
    _git(work, "push", "-q", str(origin), "main")
    snippet = _tag_check_snippet()
    env = {**os.environ, "REPO_URL": str(origin)}
    missing = subprocess.run(["bash", "-c", snippet], env=env, capture_output=True, text=True)
    assert missing.returncode != 0
    assert "::error::jr-trusted is missing" in missing.stdout and "Moving jr-trusted" in missing.stdout
    _git(work, "tag", "jr-trusted")
    _git(work, "push", "-q", str(origin), "refs/tags/jr-trusted")
    present = subprocess.run(["bash", "-c", snippet], env=env, capture_output=True, text=True)
    assert present.returncode == 0 and "::error::" not in present.stdout


# --- (a) the behavioural RED -------------------------------------------------------------------------------------
POISON = "raise SystemExit('POISONED: the PR changed a module this gate imports')\n"


def _tree(dst: Path) -> Path:
    for part in ("scripts", "jr", "apps/core/src"):
        shutil.copytree(REPO / part, dst / part, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    return dst


@pytest.fixture(scope="module")
def trees(tmp_path_factory):
    base = tmp_path_factory.mktemp("trees")
    trusted, pr = _tree(base / "trusted"), _tree(base / "pr")
    (pr / "jr" / "board_alias.py").write_text(POISON)                                  # TAG_PINNED, agent-editable
    (pr / "apps/core/src/esp_atlas_core/frontmatter.py").write_text(POISON)            # TAG_PINNED, agent-editable
    return base, trusted, pr


@pytest.mark.parametrize("gate", ["check_quotes", "receipt_guard"])
def test_today_s_form_runs_the_pr_s_module_and_the_trusted_form_never_does(trees, gate):
    base, trusted, pr = trees
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    today = subprocess.run([sys.executable, f"scripts/{gate}.py", "--help"], cwd=pr, env=env,
                           capture_output=True, text=True, timeout=120)
    assert today.returncode != 0 and "POISONED" in today.stderr + today.stdout        # the PR rewrote its own gate
    tagged = subprocess.run([sys.executable, "-I", f"trusted/scripts/{gate}.py", "--repo", "pr", "--help"], cwd=base,
                            env=env, capture_output=True, text=True, timeout=120)
    assert tagged.returncode == 0 and "POISONED" not in tagged.stderr + tagged.stdout
