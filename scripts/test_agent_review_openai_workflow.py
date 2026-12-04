"""The Actions review lane, OpenAI first (SPEC-model-providers.md rule 5 and its 2026-11-30 amendment).

- a keyless `review-tests` job runs the PR's touched Python tests at its head and hands on only their output;
- `agent-review-openai` never checks out the PR. Its proxy step is the ONLY step in the workflow whose environment
  holds OPENAI_API_KEY; that step creates `jr-key` and `jr-agent`, gives the key to `jr-key` alone and starts the
  tag's key proxy as `jr-key`; the review runs the tag's model_lanes.py as `jr-agent` with an emptied environment;
- the Claude job runs only on a recorded OpenAI fallback, and the post job posts whichever verdict came back;
- the order in this file is the order jr/providers.json names for the review lane.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "agent-review.yml"


@pytest.fixture(scope="module")
def jobs():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


def _steps(job):
    return job.get("steps") or []


def _text(x) -> str:
    return json.dumps(x)


def test_only_the_proxy_step_ever_holds_the_openai_key(jobs):
    holders = [(name, s.get("name") or s.get("id")) for name, job in jobs.items() for s in _steps(job)
               if "OPENAI_API_KEY" in _text(s)]
    assert holders == [("agent-review-openai", "Key user, agent user, and the key proxy (the only step that holds the key)")]
    step = next(s for s in _steps(jobs["agent-review-openai"]) if s.get("id") == "proxy")
    assert step["env"]["OPENAI_API_KEY"] == "${{ secrets.OPENAI_API_KEY }}"
    assert "${{" not in step["run"]                                   # passed through env:, never pasted into the script
    for name, job in jobs.items():
        assert "OPENAI_API_KEY" not in _text(job.get("env") or {}), name


def test_the_test_job_holds_no_secret_and_only_hands_on_output(jobs):
    job = jobs["review-tests"]
    assert "secrets." not in _text(job)
    assert job["permissions"] == {"contents": "read"}
    co = next(s for s in _steps(job) if str(s.get("uses", "")).startswith("actions/checkout"))
    assert co["with"]["ref"] == "${{ github.event.pull_request.head.sha }}" and co["with"]["persist-credentials"] is False
    up = next(s for s in _steps(job) if str(s.get("uses", "")).startswith("actions/upload-artifact"))
    assert up["with"]["name"] == "review-tests"
    for part in ("github.event.label.name == 'review-fallback'", "!startsWith(github.head_ref, 'jr/tick-')",
                 "github.event.pull_request.draft == false"):
        assert part in job["if"], part


def test_the_keyed_job_never_checks_out_or_runs_the_prs_code(jobs):
    job = jobs["agent-review-openai"]
    cos = [s for s in _steps(job) if str(s.get("uses", "")).startswith("actions/checkout")]
    assert [c["with"]["ref"] for c in cos] == ["refs/tags/jr-trusted"] and cos[0]["with"]["path"] == "trusted"
    runs = " ".join(str(s.get("run", "")) for s in _steps(job))
    assert "pytest" not in runs and "pip install" not in runs and "head.sha" not in _text(cos)
    assert job["permissions"] == {"contents": "read", "pull-requests": "read"}


def test_the_proxy_step_isolates_the_key_user_from_the_agent_user_and_proves_it(jobs):
    run = next(s for s in _steps(jobs["agent-review-openai"]) if s.get("id") == "proxy")["run"]
    for part in ("useradd", "jr-key", "jr-agent", "chmod 700 /home/jr-key", "umask 077",
                 "trusted/jr/key_proxy.py", "sudo -u jr-key", "--max-per-day"):
        assert part in run, part
    # the proofs fail the job when the isolation is not real
    assert "sudo -u jr-agent sudo -n true" in run
    assert "sudo -u jr-agent cat /home/jr-key/openai.env" in run
    assert "/environ" in run and "docker" in run


def test_the_review_runs_the_tags_model_lanes_as_the_agent_user_with_an_emptied_environment(jobs):
    job = jobs["agent-review-openai"]
    stage = next(s for s in _steps(job) if "/opt/jr-review" in str(s.get("run", "")) and s.get("id") != "review")
    for src in ("trusted/jr/model_lanes.py", "trusted/jr/providers.json", "trusted/docs/REVIEW-CONTRACT.md"):
        assert src in stage["run"], src
    step = next(s for s in _steps(job) if s.get("id") == "review")
    assert "secrets." not in _text(step)
    assert re.search(r"sudo -u jr-agent env -i ", step["run"])
    assert "/opt/jr-review/jr/model_lanes.py review" in step["run"] and " -I " in step["run"]
    assert "JR_OPENAI_BASE_URL=http://127.0.0.1:" in step["run"]
    assert step["env"]["JR_PROVIDER_OPENAI"] == "${{ vars.JR_PROVIDER_OPENAI }}"
    assert job["outputs"] == {"verdict": "${{ steps.review.outputs.verdict }}",
                              "fallback": "${{ steps.review.outputs.fallback }}"}


def test_the_claude_job_runs_only_on_a_recorded_openai_fallback_and_honours_its_kill(jobs):
    job = jobs["agent-review"]
    assert job["needs"] == "agent-review-openai"
    assert "needs.agent-review-openai.outputs.fallback == 'true'" in job["if"]
    key = next(s for s in _steps(job) if s.get("id") == "key")
    assert "JR_PROVIDER_ANTHROPIC" in key["run"] and key["env"]["JR_PROVIDER_ANTHROPIC"] == "${{ vars.JR_PROVIDER_ANTHROPIC }}"


def test_the_post_job_posts_whichever_verdict_came_back_and_names_the_claude_provider(jobs):
    post = jobs["agent-review-post"]
    assert post["needs"] == ["agent-review-openai", "agent-review"]
    step = next(s for s in _steps(post) if "agent_review.py comment" in str(s.get("run", "")))
    assert step["env"]["VERDICT_JSON"] == ("${{ needs.agent-review-openai.outputs.verdict || "
                                           "needs.agent-review.outputs.verdict }}")
    assert "--provider anthropic" in step["run"]          # fills it only when the verdict names none (claude -p)


def test_the_workflow_order_is_the_policy_order():
    pol = json.loads((REPO / "jr" / "providers.json").read_text()) if (REPO / "jr" / "providers.json").exists() else None
    if pol is None:
        pytest.skip("jr/providers.json lands with the model-lanes PR this one stacks on")
    assert [e["provider"] for e in pol["lanes"]["review"]] == ["openai", "anthropic"]
