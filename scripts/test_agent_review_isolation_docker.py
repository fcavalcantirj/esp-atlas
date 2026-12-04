"""The Actions OpenAI review lane's isolation, proven on Linux (SPEC-model-providers.md rule 5; #2294).

The workflow's OWN `proxy`, `stage` and `review` step scripts, extracted from .github/workflows/agent-review.yml, run in
Docker `ubuntu:24.04` as a `runner` user with passwordless sudo (as on a hosted runner), with a fake key:
- the proxy step creates `jr-key` and `jr-agent`, passes its four isolation proofs and reports configured=true;
- the review runs as `jr-agent` through the proxy to the real api.openai.com, which answers 401 naming the fake key's
  last four characters: the proxy, and only the proxy, added it; model_lanes records `auth`, exits 3, and the step
  outputs fallback=true;
- as `jr-agent`, reading jr-key's env file and the proxy's /proc/<pid>/environ is denied;
- a root search finds the key nowhere outside jr-key's home (and the harness's own script);
- negative: with jr-agent given sudo, the proxy step fails with "::error::jr-agent can sudo".

Marked `docker`; skipped without a Docker daemon, without jr/model_lanes.py (it lands with #2291), or when the
container cannot reach api.openai.com (no network is not a verdict)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "agent-review.yml"
FAKE_KEY = "sk-proj-HARNESSFAKEKEY0123456789abcdefghij"
IMAGE = "ubuntu:24.04"

RUN_SH = r'''#!/bin/bash
set -u
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null && apt-get install -y -qq python3 sudo curl procps ca-certificates >/dev/null || { echo "SETUP_FAILED"; exit 0; }
curl -s -o /dev/null --max-time 15 https://api.openai.com/v1/models || { echo "NO_NETWORK"; exit 0; }
useradd -m runner && echo 'runner ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/runner
cp -r /h /home/runner/work && chown -R runner:runner /home/runner/work && chmod 750 /home/runner
cd /home/runner/work
export GITHUB_OUTPUT=/home/runner/work/out.txt RUNNER_TEMP=/home/runner/work/temp
sudo -u runner touch "$GITHUB_OUTPUT"
run_step() { sudo -u runner --preserve-env=OPENAI_API_KEY,GITHUB_OUTPUT,RUNNER_TEMP,CONFIGURED,JR_PROVIDER_OPENAI,PR_NUMBER,HEAD_SHA,REPO bash -e "$1"; }
OPENAI_API_KEY="__FAKE__" run_step steps/proxy.sh > proxy.log 2>&1; echo "PROXY_RC=$?"
run_step steps/stage.sh > stage.log 2>&1; echo "STAGE_RC=$?"
CONFIGURED=true JR_PROVIDER_OPENAI= PR_NUMBER=7 HEAD_SHA=0123456789abcdef0123456789abcdef01234567 REPO=o/r \
  run_step steps/review.sh > review.log 2>&1; echo "REVIEW_RC=$?"
echo "--- outputs"; cat "$GITHUB_OUTPUT"
echo "--- review.log"; cat review.log
sudo -u jr-agent cat /home/jr-key/openai.env >/dev/null 2>&1 && echo "KEYFILE=readable" || echo "KEYFILE=denied"
pid=$(pgrep -u jr-key -f key_proxy.py | head -1)
sudo -u jr-agent cat "/proc/$pid/environ" >/dev/null 2>&1 && echo "ENVIRON=readable" || echo "ENVIRON=denied"
echo "LEAKS=$(grep -rl "HARNESSFAKEKEY" / --exclude-dir=proc --exclude-dir=sys --exclude-dir=h 2>/dev/null | grep -v '^/home/jr-key/' | grep -v '^/home/runner/work/run.sh$' | tr '\n' ' ')"
# the negative: a sudo-capable jr-agent must fail the proxy step
pkill -u jr-key -f key_proxy.py; sleep 1; userdel -r jr-key >/dev/null 2>&1; userdel -r jr-agent >/dev/null 2>&1
sed 's#sudo useradd --create-home --shell /usr/sbin/nologin jr-agent#&\nsudo usermod -aG sudo jr-agent; echo "jr-agent ALL=(ALL) NOPASSWD:ALL" | sudo tee /etc/sudoers.d/jr-agent >/dev/null#' steps/proxy.sh > steps/proxy-neg.sh
: > "$GITHUB_OUTPUT"
OPENAI_API_KEY="__FAKE__" run_step steps/proxy-neg.sh > proxy-neg.log 2>&1; echo "NEG_RC=$?"
grep -o "::error::jr-agent can sudo" proxy-neg.log | head -1
'''


def _docker_ok() -> bool:
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "info"], capture_output=True, timeout=30).returncode == 0


pytestmark = [pytest.mark.docker,
              pytest.mark.skipif(not (REPO / "jr" / "model_lanes.py").exists(),
                                 reason="jr/model_lanes.py is not in this tree yet (it lands with #2291)"),
              pytest.mark.skipif(not _docker_ok(), reason="no Docker daemon")]


def _steps() -> dict[str, str]:
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["agent-review-openai"]
    out = {}
    for s in job["steps"]:
        if s.get("id") == "proxy":
            out["proxy"] = s["run"]
        elif s.get("id") == "review":
            out["review"] = s["run"]
        elif "/opt/jr-review" in str(s.get("run", "")):
            out["stage"] = s["run"]
    assert set(out) == {"proxy", "stage", "review"}
    return out


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    h = tmp_path_factory.mktemp("isolation")
    for rel in ("jr/model_lanes.py", "jr/key_proxy.py", "jr/providers.json", "docs/REVIEW-CONTRACT.md"):
        dst = h / "trusted" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, dst)
    (h / "steps").mkdir()
    for name, text in _steps().items():
        (h / "steps" / f"{name}.sh").write_text(text)
    (h / "temp" / "in").mkdir(parents=True)
    for name, text in (("diff.txt", "diff --git a/x b/x\n"), ("body.txt", "body\n"), ("tests.txt", "1 passed\n")):
        (h / "temp" / "in" / name).write_text(text)
    (h / "run.sh").write_text(RUN_SH.replace("__FAKE__", FAKE_KEY))
    p = subprocess.run(["docker", "run", "--rm", "-v", f"{h}:/h:ro", IMAGE, "bash", "/h/run.sh"],
                       capture_output=True, text=True, timeout=900)
    out = p.stdout + p.stderr
    if "NO_NETWORK" in out or "SETUP_FAILED" in out:
        pytest.skip("the container cannot reach the package mirror or api.openai.com")
    return out


def test_the_proxy_step_isolates_the_key_and_reports_configured(harness):
    assert "PROXY_RC=0" in harness and "configured=true" in harness, harness[-3000:]


def test_the_review_goes_through_the_proxy_gets_a_401_on_the_fake_key_and_falls_back(harness):
    assert "STAGE_RC=0" in harness and "REVIEW_RC=0" in harness, harness[-3000:]
    assert "Incorrect API key provided" in harness and FAKE_KEY[-4:] in harness     # the proxy added the key
    assert "openai gpt-6.2-astra auth" in harness
    assert "verdict=\n" in harness and "fallback=true" in harness


def test_jr_agent_cannot_read_the_key_file_or_the_proxy_environment(harness):
    assert "KEYFILE=denied" in harness and "ENVIRON=denied" in harness


def test_the_key_is_nowhere_but_the_key_users_home(harness):
    line = next(ln for ln in harness.splitlines() if ln.startswith("LEAKS="))
    assert line.strip() == "LEAKS=", line


def test_a_sudo_capable_agent_user_fails_the_proxy_step(harness):
    assert "NEG_RC=0" not in harness and "::error::jr-agent can sudo" in harness
