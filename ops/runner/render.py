#!/usr/bin/env python3
"""Render Jr's systemd user units from ops/runner/jobs.json (ops/runner/README.md).

    python3 ops/runner/render.py --values VALUES.json --out DIR [--check]

VALUES.json maps each placeholder name (JR_HOME, JR_CLONE, EXEC_CLONE, REVIEW_CLONE, HEAL_CLONE, TELEMETRY_CLONE,
LAB_CLONE, PYTHON, COMPOSIO_PYTHON, LAB_PYTHON, SHARED, RECEIPTS) to the runner's real path. It lives on the runner
only, never in this public repository. DIR receives `jr-<job>.service`, `jr-<job>.timer` for a scheduled job, and
`env/jr-<job>.env.example` (the environment file's variable NAMES, no values). A placeholder without a value is
refused, never rendered blank. `--check` runs `systemd-analyze verify` on the result. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JOBS = HERE / "jobs.json"
PLACEHOLDER = re.compile(r"@([A-Z_]+)@")
# Every lock two users may take during a switch (hermes as the operator, a timer as jr) lives in one shared directory:
# with fs.protected_regular=1 a lock file one user created in sticky /tmp cannot be opened with O_CREAT by the other.
LOCK_ENV = {"JR_LOCK": "jr-tick.lock", "JR_TICK_LOCK": "jr-tick-run.lock", "JR_DEMAND_LOCK": "jr-demand.lock",
            "JR_DELEGATE_LOCK": "jr-delegate.lock"}


def load_jobs(path: Path = JOBS) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["jobs"]


def _fill(text: str, values: dict) -> str:
    missing = sorted({m for m in PLACEHOLDER.findall(text) if not values.get(m)})
    if missing:
        raise SystemExit(f"render: no value for {', '.join(missing)}")
    return PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), text)


def service(job: dict) -> str:
    name = job["name"]
    receipt = f"@RECEIPTS@/{name}.ran"
    env = {**{k: f"@SHARED@/{v}" for k, v in LOCK_ENV.items()}, **job.get("unit_env", {})}
    lines = ["[Unit]", f"Description=EspAtlas Jr: {name} ({job['scan'][0]})", "After=network-online.target", "",
             "[Service]", f"Type={'simple' if job.get('long_running') else 'oneshot'}",
             f"WorkingDirectory={job['workdir']}"]
    lines += [f"EnvironmentFile=@JR_HOME@/.config/espatlas-jr/{f}.env" for f in job["env_files"]]
    lines.append(f"EnvironmentFile=@JR_HOME@/.config/espatlas-jr/jr-{name}.env")
    lines += [f"Environment={k}={v}" for k, v in sorted(env.items())]
    lines.append(f"ExecStart={job['exec']}")
    if job.get("long_running"):
        lines += [f"ExecStartPost=/bin/sh -c 'echo \"running $$(date -u +%%Y-%%m-%%dT%%H:%%M:%%SZ)\" > {receipt}'",
                  f"ExecStopPost=/bin/sh -c 'echo \"$$SERVICE_RESULT stopped $$(date -u +%%Y-%%m-%%dT%%H:%%M:%%SZ)\" > {receipt}'",
                  "Restart=on-failure", "RestartSec=60"]
    else:
        lines += [f"ExecStopPost=/bin/sh -c 'echo \"$$SERVICE_RESULT $$(date -u +%%Y-%%m-%%dT%%H:%%M:%%SZ)\" > {receipt}'",
                  f"TimeoutStartSec={job['timeout_min']}min"]
    if job.get("detaches"):
        lines.append("KillMode=process")             # its delegate runs on, detached, after the entry point exits
    lines += ["NoNewPrivileges=yes", "UMask=0027",
              f"StandardOutput=append:@JR_HOME@/log/{name}.log", f"StandardError=append:@JR_HOME@/log/{name}.log"]
    if job.get("long_running"):
        lines += ["", "[Install]", "WantedBy=default.target"]
    return "\n".join(lines) + "\n"


def timer(job: dict) -> str:
    return "\n".join([
        "[Unit]", f"Description=EspAtlas Jr: {job['name']} schedule", "", "[Timer]",
        f"OnCalendar={job['on_calendar']}", "AccuracySec=30s", f"Persistent={'true' if job.get('persistent') else 'false'}",
        f"Unit=jr-{job['name']}.service", "", "[Install]", "WantedBy=timers.target"]) + "\n"


HEADER = "# {0}.env: names only. Mode 0600, owner jr. Values come from the runner, never from git."


def env_example(job: dict) -> str:
    return "\n".join([HEADER.format(f"jr-{job['name']}"), *(f"{k}=" for k in job["settings"])]) + "\n"


def secrets_example(jobs: list[dict], env_file: str) -> str:
    """keys.env (every job) or delegate.env (the delegate's jobs only): each secret with the jobs that read it."""
    users: dict[str, list[str]] = {}
    for j in jobs:
        if env_file in j["env_files"]:
            for k in j["secrets"]:
                if (k == "CLAUDE_CODE_OAUTH_TOKEN") == (env_file == "delegate"):
                    users.setdefault(k, []).append(j["name"])
    return "\n".join([HEADER.format(env_file), *(f"# read by: {', '.join(v)}\n{k}=" for k, v in sorted(users.items()))]) + "\n"


def render(jobs: list[dict], values: dict, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    (out / "env").mkdir(exist_ok=True)
    written = []
    for job in jobs:
        files = {out / f"jr-{job['name']}.service": service(job),
                 out / "env" / f"jr-{job['name']}.env.example": env_example(job)}
        if job.get("on_calendar"):
            files[out / f"jr-{job['name']}.timer"] = timer(job)
        for path, text in files.items():
            path.write_text(_fill(text, values), encoding="utf-8")
            written.append(path)
    for env_file in ("keys", "delegate"):
        path = out / "env" / f"{env_file}.env.example"
        path.write_text(secrets_example(jobs, env_file), encoding="utf-8")
        written.append(path)
    return written


def check(out: Path) -> int:
    exe = shutil.which("systemd-analyze")
    if exe is None:
        print("render: systemd-analyze not found", file=sys.stderr)
        return 2
    p = subprocess.run([exe, "verify", "--man=no", *sorted(str(f) for f in out.glob("jr-*.*"))],
                       capture_output=True, text=True)
    print(p.stdout + p.stderr, end="")
    return p.returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--values", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    written = render(load_jobs(), json.loads(a.values.read_text(encoding="utf-8")), a.out)
    print(f"render: {len(written)} files in {a.out}")
    return check(a.out) if a.check else 0


if __name__ == "__main__":
    sys.exit(main())
