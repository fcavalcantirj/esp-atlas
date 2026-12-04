"""Tests for .github/workflows/deploy-check.yml, the production promotion gate (2026-12-04 outage: a build whose every
/api route answered 500 went live). Vercel's Deployment Checks hold each production deployment until this check
passes (https://vercel.com/docs/deployment-checks); the workflow probes the deployment and reports the result as a
commit status on the deployed sha. It holds no Vercel token and never deploys or promotes anything itself."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "deploy-check.yml"
STATUS_ACTION = re.compile(r"^vercel/repository-dispatch/actions/status@[0-9a-f]{40}$")
CHECK_NAME = "Vercel - esp-atlas: api-probe"
SKIP_LINE = "deploy-check skipped: VERCEL_AUTOMATION_BYPASS_SECRET is not set"


@pytest.fixture(scope="module")
def text():
    return WORKFLOW.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def wf(text):
    return yaml.safe_load(text)


@pytest.fixture(scope="module")
def job(wf):
    assert list(wf["jobs"]) == ["api-probe"]
    return wf["jobs"]["api-probe"]


def test_it_runs_only_on_vercels_deployment_ready_event_for_production(wf, job):
    assert wf[True] == {"repository_dispatch": {"types": ["vercel.deployment.ready"]}}
    assert job["if"] == "github.event.client_payload.environment == 'production'"
    assert 1 <= job["timeout-minutes"] <= 15


def test_least_privilege_and_no_vercel_token(wf, text):
    assert wf["permissions"] == {"contents": "read", "statuses": "write", "actions": "read"}
    assert "VERCEL_TOKEN" not in text
    assert not re.search(r"\bvercel (deploy|promote|rollback|alias)\b", text)


def test_the_first_step_reports_the_check_on_the_deployed_commit_pinned_by_sha(job):
    first = job["steps"][0]
    assert STATUS_ACTION.match(first["uses"]), first["uses"]
    assert first["with"] == {"name": CHECK_NAME}


def test_the_probe_comes_from_the_default_branch_never_from_the_payload(job):
    checkouts = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout")]
    assert len(checkouts) == 1
    assert "ref" not in (checkouts[0].get("with") or {})


def test_the_probe_step_skips_with_one_line_without_the_secret_and_reads_untrusted_input_from_env(job):
    probe = [s for s in job["steps"] if "probe-deployment.mjs" in str(s.get("run", ""))]
    assert len(probe) == 1
    step = probe[0]
    assert step["env"] == {
        "VERCEL_AUTOMATION_BYPASS_SECRET": "${{ secrets.VERCEL_AUTOMATION_BYPASS_SECRET }}",
        "DEPLOYMENT_URL": "${{ github.event.client_payload.url }}",
    }
    run = step["run"]
    assert "${{" not in run, "payload values reach the shell through env only"
    assert SKIP_LINE in run
    assert 'node apps/web/scripts/probe-deployment.mjs "$DEPLOYMENT_URL"' in run
    skip_at, probe_at = run.index(SKIP_LINE), run.index("node apps/web/scripts/probe-deployment.mjs")
    assert skip_at < probe_at
