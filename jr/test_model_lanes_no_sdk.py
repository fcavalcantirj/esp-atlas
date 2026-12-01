"""model_lanes on an interpreter WITHOUT jr/requirements-agents.txt (the runner's state until its job-user migration;
#2293's BLOCK, 2026-11-30): the OpenAI coding lane is then `not_configured`, a provider failure, so the policy falls
through to the Claude delegate exactly as DEPLOY.md promises. Before the fix the SDK import raised ModuleNotFoundError
out of the lane: the child died with no verdict line and the Claude delegate never ran. The review lane is stdlib only
and never needs the SDK."""
from __future__ import annotations

import json
import os
import sys

import pytest

import model_lanes as ml
from test_model_lanes import POLICY, _git, repo  # noqa: F401


@pytest.fixture
def no_sdk(monkeypatch):
    for name in ("agents", "agents.exceptions", "agents.testing", "openai", "openai.types", "openai.types.shared"):
        monkeypatch.setitem(sys.modules, name, None)            # `import agents` -> ImportError


def test_without_the_sdk_the_coding_lane_is_not_configured(no_sdk, repo):
    with pytest.raises(ml.ProviderFailure) as e:
        ml.openai_coding(POLICY["lanes"]["coding"][0], "fix f", str(repo),
                         {"JR_OPENAI_BASE_URL": "http://127.0.0.1:18765/v1", "PATH": os.environ["PATH"]}, {})
    assert e.value.kind == "not_configured" and "openai-agents" in e.value.detail


def test_without_the_sdk_the_delegate_falls_through_to_claude_and_writes_its_verdict(no_sdk, repo, tmp_path, capsys):
    fake = tmp_path / "delegate.py"
    fake.write_text("import json\nprint(json.dumps({'verdict': 'PASS', 'reason': 'claude ran'}))\n")
    rc = ml.delegate_main(["--fallback-python", sys.executable, "--fallback-delegate", str(fake),
                           "--state-dir", str(tmp_path / "s"), "--", "--repo", str(repo), "--no-merge", "--task", "T"],
                          env={"PATH": os.environ["PATH"], "JR_OPENAI_BASE_URL": "http://127.0.0.1:18765/v1"},
                          policy=POLICY)
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and last["provider"] == "anthropic" and last["reason"] == "claude ran"
    assert last["failures"][0]["provider"] == "openai" and last["failures"][0]["kind"] == "not_configured"


def test_the_review_lane_needs_no_sdk(no_sdk):
    post = lambda url, payload, timeout: (200, json.dumps({"status": "completed", "output": [  # noqa: E731
        {"type": "message", "content": [{"type": "output_text", "text": json.dumps(
            {"verdict": "PASS", "head": "a" * 40, "findings": [], "checked": []})}]}]}).encode())
    out = ml.openai_review(POLICY["lanes"]["review"][0], "p", ".", {"JR_OPENAI_BASE_URL": "http://127.0.0.1:1/v1"},
                           {"head": "a" * 40, "post": post})
    assert out["verdict"]["verdict"] == "PASS"
