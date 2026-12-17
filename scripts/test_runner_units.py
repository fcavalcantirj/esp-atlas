"""ops/runner/ — Jr's jobs as systemd user units of an unprivileged `jr` user (docs: ops/runner/README.md).

The units are rendered from ONE list, ops/runner/jobs.json, by ops/runner/render.py; the runner's real paths live only in
an uncommitted values file. What these tests hold:
- every job renders to a service (and a timer when it is scheduled) with no placeholder left, and the set passes
  `systemd-analyze verify` (skipped where the binary is absent; CI's ubuntu-latest has it);
- every entry point a unit starts exists in the repo (a job whose entry point is still in an open PR says which);
- every environment name a job's code reads directly is listed for that job (as an env-file name, a unit setting or a
  documented default), so a new knob cannot reach the runner unlisted;
- no job is ever given OPENAI_API_KEY or ANTHROPIC_API_KEY (SPEC-model-providers.md rule 5);
- the cross-user locks all live in the shared directory, never in /tmp (protected_regular makes a /tmp lock created by
  one user unopenable by the other);
- nothing committed names a host, a user or a home path."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RUNNER = REPO / "ops" / "runner"
sys.path.insert(0, str(RUNNER))

import render  # noqa: E402

FAKE = {"JR_HOME": "/home/u", "JR_CLONE": str(REPO), "EXEC_CLONE": str(REPO), "REVIEW_CLONE": str(REPO),
        "HEAL_CLONE": str(REPO), "TELEMETRY_CLONE": str(REPO), "LAB_CLONE": str(REPO),
        "PYTHON": sys.executable, "COMPOSIO_PYTHON": sys.executable, "LAB_PYTHON": sys.executable,
        "SHARED": "/run/jr-shared", "RECEIPTS": "/srv/jr-receipts"}
JOBS = render.load_jobs()
NAME_RE = re.compile(r"""(?:\b(?:get|environ|env|cfg|source)(?:\.get)?\(\s*["']([A-Z][A-Z0-9_]{2,})["']"""
                     r"""|\b(?:env|environ|cfg)\[["']([A-Z][A-Z0-9_]{2,})["']|\$\{([A-Z][A-Z0-9_]{2,}))""")
NOT_CONFIG = {"PATH", "USER", "HOME", "HEAD", "BASH_SOURCE", "PYTHONPATH", "XDG_STATE_HOME", "PR_NUMBER", "VERDICT_FILE",
              "VERDICT_JSON", "DISPATCHED_AT", "REPO", "SOURCE", "SNAPSHOT_URL", "COUNTS_LOCKED"}


def rendered(tmp_path) -> Path:
    out = tmp_path / "units"
    render.render(JOBS, FAKE, out)
    return out


def test_the_list_holds_every_jr_job_on_the_runner_once():
    names = [j["name"] for j in JOBS]
    assert len(names) == len(set(names)) == 14
    assert set(names) == {"counts", "review", "tick", "build-targets", "heal", "demand", "daily", "telemetry",
                          "relay", "lab", "uptime", "judge-snapshot", "judge-daily", "judge-weekly"}


def test_each_judge_job_runs_one_subcommand_judge_store_accepts_on_its_schedule():
    choices = re.search(r'add_argument\("cmd", choices=\[([^\]]*)\]', (REPO / "jr/judge_store.py").read_text())
    accepted = set(re.findall(r'"(\w+)"', choices.group(1)))
    want = {"judge-snapshot": ("snapshot", "*-*-* 12:20:00 UTC", 20), "judge-daily": ("daily", "*-*-* 20:00:00 UTC", 10),
            "judge-weekly": ("weekly", "Sun *-*-* 20:05:00 UTC", 15)}
    by = {j["name"]: j for j in JOBS}
    for name, (cmd, cal, timeout) in want.items():
        j = by[name]
        assert j["exec"] == f"@COMPOSIO_PYTHON@ jr/judge_store.py {cmd}" and cmd in accepted, name
        assert (j["on_calendar"], j["timeout_min"], j.get("persistent")) == (cal, timeout, True), name
        assert j["workdir"] == "@TELEMETRY_CLONE@" and j["env_files"] == ["keys"], name
        assert set(j["scan"]) >= {"jr/judge_store.py", "jr/judge_detect.py", "jr/notify.py", "jr/runner_gates.py"}, name


def test_the_daily_unit_outlasts_a_launch():
    """The launcher runs its items inside the unit: 3 items took 37 min on 2026-12-14, past the 30 min the unit
    allowed (TimeoutStartSec kills the entry point mid-item). The unit's limit keeps a margin over a measured launch."""
    daily = next(j for j in JOBS if j["name"] == "daily")
    assert daily["timeout_min"] >= 90


def test_the_relay_runs_every_day():
    relay = next(j for j in JOBS if j["name"] == "relay")
    assert relay["on_calendar"] == "*-*-* 19:00:00 UTC"


def test_every_job_renders_with_no_placeholder_left(tmp_path):
    out = rendered(tmp_path)
    for j in JOBS:
        svc = (out / f"jr-{j['name']}.service").read_text()
        assert "@" not in re.sub(r"[\w.+-]+@[\w.-]+", "", svc), j["name"]   # no @PLACEHOLDER@ (an email is not one)
        assert (out / f"jr-{j['name']}.timer").exists() == bool(j.get("on_calendar")), j["name"]
        assert (out / "env" / f"jr-{j['name']}.env.example").exists()


def test_a_missing_value_is_refused_not_rendered_blank(tmp_path):
    values = dict(FAKE)
    values.pop("SHARED")
    with pytest.raises(SystemExit, match="SHARED"):
        render.render(JOBS, values, tmp_path / "u")


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze not on this host (CI has it)")
def test_the_rendered_units_pass_systemd_analyze_verify(tmp_path):
    out = rendered(tmp_path)
    files = sorted(str(p) for p in out.glob("jr-*.*"))
    p = subprocess.run(["systemd-analyze", "verify", "--man=no", *files], capture_output=True, text=True)
    problems = [ln for ln in (p.stdout + p.stderr).splitlines() if "jr-" in ln]
    assert p.returncode == 0 and not problems, p.stdout + p.stderr


def test_every_entry_point_exists_or_names_the_pr_that_brings_it():
    for j in JOBS:
        for f in j["scan"]:
            if not (REPO / f).exists():
                assert j.get("pending_pr"), f"{j['name']}: {f} is missing and no pending_pr says why"


def test_every_environment_name_a_job_reads_is_listed_for_it():
    for j in JOBS:
        listed = set(j["secrets"]) | set(j["settings"]) | set(j.get("unit_env", {})) | set(j["defaults_ok"])
        listed |= set(render.LOCK_ENV)
        for f in j["scan"]:
            p = REPO / f
            if not p.exists():
                continue
            read = {next(g for g in m.groups() if g) for m in NAME_RE.finditer(p.read_text(encoding="utf-8"))}
            missing = sorted(read - listed - NOT_CONFIG)
            assert not missing, f"{j['name']}: {f} reads {missing}, not listed in ops/runner/jobs.json"


def test_no_job_is_ever_given_a_model_provider_key(tmp_path):
    out = rendered(tmp_path)
    for j in JOBS:
        names = set(j["secrets"]) | set(j["settings"]) | set(j.get("unit_env", {}))
        assert not names & {"OPENAI_API_KEY", "ANTHROPIC_API_KEY"}, j["name"]
    for p in out.rglob("*"):
        if p.is_file():
            assert "OPENAI_API_KEY" not in p.read_text() and "ANTHROPIC_API_KEY" not in p.read_text(), p.name


def test_every_cross_user_lock_is_in_the_shared_directory(tmp_path):
    out = rendered(tmp_path)
    for j in JOBS:
        svc = (out / f"jr-{j['name']}.service").read_text()
        for var in render.LOCK_ENV:
            assert f"{var}={FAKE['SHARED']}/" in svc, (j["name"], var)
        assert "/tmp/" not in render.service(j), j["name"]                 # the template, not the fake values


def test_the_delegate_jobs_take_the_delegate_lock_the_heal_supervisor_checks(tmp_path):
    out = rendered(tmp_path)
    daily = (out / "jr-daily.service").read_text()
    assert re.search(r"ExecStart=/usr/bin/flock -n -E 75 \S+/jr-delegate\.lock ", daily)


def test_every_unit_leaves_a_receipt_the_daily_line_counts(tmp_path):
    out = rendered(tmp_path)
    for j in JOBS:
        svc = (out / f"jr-{j['name']}.service").read_text()
        assert f"{FAKE['RECEIPTS']}/{j['name']}.ran" in svc, j["name"]
        assert "$$SERVICE_RESULT" in svc, j["name"]          # $$: systemd passes a literal $ to the shell


def test_nothing_committed_names_a_host_a_user_or_a_home_path():
    for p in RUNNER.rglob("*"):
        if not p.is_file() or p.suffix == ".pyc":
            continue
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"/home/[a-z]|/Users/|\.local\b(?!/state)|browbot|brownet|raspberry", text), p.name


def test_the_claude_login_reaches_only_the_delegate_jobs(tmp_path):
    out = rendered(tmp_path)
    for j in JOBS:
        svc = (out / f"jr-{j['name']}.service").read_text()
        assert ("delegate.env" in svc) == bool(j.get("delegate")), j["name"]
        assert ("CLAUDE_CODE_OAUTH_TOKEN" in j["secrets"]) == bool(j.get("delegate")), j["name"]
    keys = (out / "env" / "keys.env.example").read_text()
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in keys and "GH_TOKEN=" in keys
    assert "CLAUDE_CODE_OAUTH_TOKEN=" in (out / "env" / "delegate.env.example").read_text()


def test_a_job_whose_delegate_detaches_is_not_killed_when_its_entry_point_exits(tmp_path):
    out = rendered(tmp_path)
    for j in JOBS:
        svc = (out / f"jr-{j['name']}.service").read_text()
        assert ("KillMode=process" in svc) == bool(j.get("detaches")), j["name"]


# ─── every unit runs main's code: its clone is updated before it starts (2026-12-05) ─────────────────────────────────
# Nothing else updates a clone under the runner: the operator's hermes wrappers fetched and detached the telemetry clone,
# and only the tick fast-forwards its own clone in code (scripts/jr-tick.sh). Without these lines the judge, relay and
# uptime units would run the commit the clone was made at, forever. A `-` prefix: a failed fetch (GitHub down) never
# stops the job, which then runs the last code it has.
PRE_GIT = "/usr/bin/timeout 90 /usr/bin/git -C {clone} "  # a stalled fetch costs 90 s, never the job's whole budget
TICK_LOCK = "/usr/bin/flock -n @SHARED@/jr-tick.lock "        # what jr-tick.sh holds (runner_gates.tick_lock_path)
DELEGATE_LOCK = "/usr/bin/flock -n @SHARED@/jr-delegate.lock "  # what the daily launcher holds while a delegate runs
CLONE_UPDATE = {
    # the tick's clone stays on branch main (jr-tick.sh fast-forwards it; tools.py's PR helpers `git checkout main` in
    # it), so it is fast-forwarded, never detached; skipped while a tick runs in it
    "@JR_CLONE@": (TICK_LOCK, "merge -q --ff-only origin/main"),
    # the delegate works on a branch IN this clone; moving its HEAD mid-run would put the delegate's commits on a
    # detached HEAD, so the update waits for the delegate lock (skipped while one runs)
    "@EXEC_CLONE@": (DELEGATE_LOCK, "checkout -q --detach origin/main"),
    # the operator's jr-telemetry.sh sequence, verbatim
    "@TELEMETRY_CLONE@": ("", "checkout -q --detach origin/main"),
}
SELF_UPDATING = {"tick"}            # scripts/jr-tick.sh: fetch + merge --ff-only on a clean tree before the tick runs
OWN_CLONE = {"lab"}                 # long-running, its own clone (jr/lab/service.py --clone)


def _pre_lines(service_text: str) -> list[str]:
    return [line for line in service_text.splitlines() if line.startswith("ExecStartPre=")]


def test_every_clone_unit_updates_its_clone_from_main_before_it_runs():
    want_jobs = [j for j in JOBS if j["workdir"] in CLONE_UPDATE and j["name"] not in SELF_UPDATING | OWN_CLONE]
    assert {j["name"] for j in want_jobs} == {"counts", "demand", "build-targets", "review", "heal", "uptime",
                                              "daily", "relay", "telemetry", "judge-snapshot", "judge-daily",
                                              "judge-weekly"}
    for job in want_jobs:
        lock, update = CLONE_UPDATE[job["workdir"]]
        git = PRE_GIT.format(clone=job["workdir"])
        text = render.service(job)
        assert _pre_lines(text) == [f"ExecStartPre=-{lock}{git}fetch -q origin main",
                                    f"ExecStartPre=-{lock}{git}{update}"], job["name"]
        lines = text.splitlines()
        assert lines.index(_pre_lines(text)[-1]) + 1 == lines.index(f"ExecStart={job['exec']}"), job["name"]


def test_the_tick_clone_is_never_detached():
    for job in JOBS:
        if job["workdir"] == "@JR_CLONE@":
            assert "--detach" not in render.service(job), job["name"]


def test_a_self_updating_or_own_clone_job_gets_no_update_step():
    for job in JOBS:
        if job["name"] in SELF_UPDATING | OWN_CLONE:
            assert _pre_lines(render.service(job)) == [], job["name"]
    tick_sh = (REPO / "scripts/jr-tick.sh").read_text()
    assert "git fetch -q origin main" in tick_sh and "git merge -q --ff-only origin/main" in tick_sh


def test_a_failed_update_never_stops_the_job(tmp_path):
    out = rendered(tmp_path)
    pre = [line for f in out.glob("jr-*.service") for line in _pre_lines(f.read_text())]
    assert pre and all(line.startswith("ExecStartPre=-/usr/bin/") for line in pre)


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.mark.skipif(shutil.which("flock") is None or shutil.which("timeout") is None,
                    reason="flock(1) is util-linux and timeout(1) coreutils; CI's ubuntu-latest has both")
@pytest.mark.parametrize("placeholder", sorted(CLONE_UPDATE))
def test_the_rendered_steps_bring_a_clone_to_origin_main_and_wait_for_a_running_holder(tmp_path, placeholder):
    origin, clone, shared = tmp_path / "origin.git", tmp_path / "clone", tmp_path / "shared"
    shared.mkdir()
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(clone))
    for n in (1, 2):
        _git(clone, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", f"c{n}")
        if n == 1:
            _git(clone, "push", "-q", "origin", "main")
            first = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", "main")
    tip = _git(clone, "rev-parse", "HEAD")
    _git(clone, "reset", "-q", "--hard", first)                     # the clone is a commit behind origin/main
    _git(clone, "update-ref", "refs/remotes/origin/main", first)
    job = next(j for j in JOBS if j["workdir"] == placeholder and j["name"] not in SELF_UPDATING | OWN_CLONE)
    values = {**FAKE, "JR_CLONE": str(clone), "EXEC_CLONE": str(clone), "TELEMETRY_CLONE": str(clone),
              "SHARED": str(shared)}
    steps = [render._fill(line.split("=", 1)[1].lstrip("-"), values) for line in _pre_lines(render.service(job))]
    lock = CLONE_UPDATE[placeholder][0]
    if lock:                                                           # held: the update is skipped, the job still runs
        import fcntl
        with open(shared / lock.split("/")[-1].strip(), "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)                           # a tick or a delegate working in the clone
            for step in steps:
                assert subprocess.run(step.split(), capture_output=True).returncode != 0
            assert _git(clone, "rev-parse", "HEAD") == first
            fcntl.flock(held, fcntl.LOCK_UN)
    for step in steps:
        subprocess.run(step.split(), check=True, capture_output=True)
    assert _git(clone, "rev-parse", "HEAD") == tip
    branch = subprocess.run(["git", "symbolic-ref", "-q", "--short", "HEAD"], cwd=clone, capture_output=True, text=True)
    assert (branch.stdout.strip() == "main") == (placeholder == "@JR_CLONE@")
