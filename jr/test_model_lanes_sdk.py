"""jr/model_lanes.py's OpenAI coding loop through the real Agents SDK, driven by the SDK's own ScriptedModel: no
network, no key. The loop refuses escapes, commits on the branch, and tells a real FAIL from a provider failure."""
from __future__ import annotations

import os
import sys

import pytest

agents_sdk = pytest.importorskip("agents")
from agents.testing import ScriptedModel, assistant_message, function_call  # noqa: E402

import model_lanes as ml  # noqa: E402
from test_model_lanes import ENV, POLICY, _git, repo  # noqa: E402,F401


# --- the coding loop through the real SDK (scripted model: no network, no key) -----------------------------------------

def _coding(repo, tmp_path, steps, **ctx):
    model = ScriptedModel(steps)
    out = ml.openai_coding(POLICY["lanes"]["coding"][0], "fix f", str(repo),
                           {**ENV, "PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_AUTHOR_NAME": "t",
                            "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"},
                           {"model": model, "python": sys.executable, **ctx})
    return out, model


def test_the_sdk_loop_refuses_an_escape_then_fixes_and_commits(repo, tmp_path):
    out, model = _coding(repo, tmp_path, [
        [function_call("read_file", {"path": "../outside.txt"}, call_id="1")],
        [function_call("run_command", {"argv": ["bash", "-c", "cat ~/.ssh/id_rsa"]}, call_id="2")],
        [function_call("write_file", {"path": "m.py", "content": "def f():\n    return 2\n"}, call_id="3")],
        [function_call("run_command", {"argv": ["pytest", "-q"]}, call_id="4")],
        [function_call("run_command", {"argv": ["git", "commit", "-am", "fix f"]}, call_id="5")],
        [assistant_message("DONE: f returns 2, test passes")],
    ])
    assert out["verdict"] == {"verdict": "PASS", "reason": "f returns 2, test passes"}
    tool_outputs = [str(i.get("output", "")) for c in model.calls for i in (c.input if isinstance(c.input, list) else [])
                    if isinstance(i, dict) and i.get("type") == "function_call_output"]
    assert any(o.startswith("REFUSED") for o in tool_outputs)
    assert _git(repo, "log", "-1", "--format=%s").strip() == "fix f"
    assert (repo.parent / "outside.txt").read_text() == "secret-ish"


def test_failed_is_a_real_answer(repo, tmp_path):
    out, _ = _coding(repo, tmp_path, [[assistant_message("FAILED: the test asks for something impossible")]])
    assert out["verdict"] == {"verdict": "FAIL", "reason": "the test asks for something impossible"}


def test_an_answer_without_done_or_failed_is_no_verdict_and_the_worktree_is_reset(repo, tmp_path):
    start = _git(repo, "rev-parse", "HEAD").strip()
    with pytest.raises(ml.ProviderFailure) as e:
        _coding(repo, tmp_path, [
            [function_call("write_file", {"path": "m.py", "content": "broken"}, call_id="1")],
            [function_call("run_command", {"argv": ["git", "commit", "-am", "half"]}, call_id="2")],
            [assistant_message("I think it's fine")],
        ], start=start)
    assert e.value.kind == "no_verdict"
    assert _git(repo, "rev-parse", "HEAD").strip() == start and "return 1" in (repo / "m.py").read_text()


def test_running_out_of_turns_is_a_real_fail_not_a_fallback(repo, tmp_path):
    steps = [[function_call("list_files", {}, call_id=str(i))] for i in range(5)]
    out, _ = _coding(repo, tmp_path, steps, max_turns=3)
    assert out["verdict"]["verdict"] == "FAIL" and "turns" in out["verdict"]["reason"]


def test_a_model_transport_error_is_a_provider_failure_and_resets(repo, tmp_path):
    import httpx
    import openai
    start = _git(repo, "rev-parse", "HEAD").strip()
    err = openai.APIStatusError("quota", response=httpx.Response(429, request=httpx.Request("POST", "http://x")),
                                body=None)
    with pytest.raises(ml.ProviderFailure) as e:
        _coding(repo, tmp_path, [[function_call("write_file", {"path": "m.py", "content": "x"}, call_id="1")], err],
                start=start)
    assert e.value.kind == "rate_limit" and "return 1" in (repo / "m.py").read_text()


def test_the_coding_tools_offered_to_the_model_are_exactly_the_confined_set(repo, tmp_path):
    _, model = _coding(repo, tmp_path, [[assistant_message("DONE: nothing to do")]])
    assert sorted(t.name for t in model.calls[0].tools) == ["grep", "list_files", "read_file", "run_command",
                                                            "write_file"]


