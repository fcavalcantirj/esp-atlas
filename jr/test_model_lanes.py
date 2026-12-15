"""jr/model_lanes.py — OpenAI first, Anthropic second, for Jr's review and coding lanes (SPEC-model-providers.md,
amended 2026-11-30: the plain OpenAI API through the key proxy, never the Codex CLI).

Rules under test:
- the order comes from jr/providers.json; JR_PROVIDER_<NAME>=0 drops a provider from every lane;
- a lane moves on ONLY on a provider failure (not configured, auth, 429, 5xx, timeout, connection, no verdict,
  too large, day cap); a real answer (a review BLOCK, a coding FAIL) is final;
- every result records the provider and model; every result is scrubbed for an OpenAI key before anyone sees it;
- the coding tools stay inside the worktree, run only allowlisted commands, without a shell and without a key.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import model_lanes as ml

HEAD = "0123456789abcdef0123456789abcdef01234567"
KEY = "sk-proj-" + "A1b2C3d4" * 6
POLICY = {
    "lanes": {"review": [{"provider": "openai", "model": "gpt-x", "effort": "high"},
                         {"provider": "anthropic", "model": "claude-y"}],
              "coding": [{"provider": "openai", "model": "gpt-x", "effort": "high"},
                         {"provider": "anthropic", "model": "claude-y"}]},
    "max_runs_per_day": {"review": 2, "coding": 1},
    "max_proxy_requests_per_day": 100,
}
PASS = {"verdict": "PASS", "head": HEAD, "findings": [], "checked": ["read the diff"]}
BLOCK = {"verdict": "BLOCK", "head": HEAD, "findings": [{"file": "a.py", "line": 1, "summary": "s", "failure": "f"}],
         "checked": []}


def _ok(answer):
    return lambda entry, prompt, workdir, env, context: {"verdict": answer, "output": "x"}


def _fail(kind):
    def p(entry, prompt, workdir, env, context):
        raise ml.ProviderFailure(kind, "detail")
    return p


def _run(lane="review", providers=None, env=None, tmp=None, policy=POLICY, **kw):
    return ml.run(lane, "prompt", str(tmp or "."), env=env or {}, policy=policy, providers=providers,
                  state_path=(tmp / "state.json") if tmp else None, today="2026-11-30", **kw)


# --- the committed policy ------------------------------------------------------------------------------------------
def test_the_committed_policy_is_openai_first_then_anthropic_on_both_lanes():
    pol = ml.load_policy()
    for lane in ("review", "coding"):
        assert [e["provider"] for e in pol["lanes"][lane]] == ["openai", "anthropic"]
        assert pol["lanes"][lane][0]["model"] and pol["lanes"][lane][0]["effort"] in ("low", "medium", "high")
        assert isinstance(pol["max_runs_per_day"][lane], int) and pol["max_runs_per_day"][lane] > 0
    assert isinstance(pol["max_proxy_requests_per_day"], int)


@pytest.mark.parametrize("bad", [{}, {"lanes": {"review": []}}, {**POLICY, "lanes": {**POLICY["lanes"], "x": []}},
                                 {**POLICY, "lanes": {"review": [{"provider": "codex", "model": "m"}],
                                                      "coding": POLICY["lanes"]["coding"]}}])
def test_a_malformed_policy_is_refused(tmp_path, bad):
    p = tmp_path / "p.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        ml.load_policy(p)


def test_model_lanes_and_the_proxy_and_the_policy_are_human_only():
    import code_canary
    for path in ("jr/providers.json", "jr/model_lanes.py", "jr/key_proxy.py"):
        assert code_canary.is_human_only(path), path


# --- order, fallback, finality ---------------------------------------------------------------------------------------
def test_openai_answers_first_and_the_result_names_it(tmp_path):
    r = _run(providers={("review", "openai"): _ok(PASS), ("review", "anthropic"): _fail("auth")}, tmp=tmp_path)
    assert r["provider"] == "openai" and r["model"] == "gpt-x"
    assert r["verdict"] == {**PASS, "provider": "openai", "model": "gpt-x"}    # the verdict JSON itself records it
    assert r["failures"] == []


@pytest.mark.parametrize("kind", sorted(ml.FAILURE_KINDS))
def test_every_provider_failure_moves_to_the_next_provider_and_is_recorded(tmp_path, kind):
    r = _run(providers={("review", "openai"): _fail(kind), ("review", "anthropic"): _ok(PASS)}, tmp=tmp_path)
    assert r["provider"] == "anthropic" and r["verdict"]["provider"] == "anthropic"
    assert r["failures"] == [{"provider": "openai", "model": "gpt-x", "kind": kind, "detail": "detail"}]


def test_a_block_is_final_never_retried_elsewhere_for_a_pass(tmp_path):
    called = []
    r = _run(providers={("review", "openai"): _ok(BLOCK),
                        ("review", "anthropic"): lambda *a: called.append(1) or {"verdict": PASS}}, tmp=tmp_path)
    assert r["verdict"]["verdict"] == "BLOCK" and r["provider"] == "openai" and called == []


def test_a_coding_fail_is_final(tmp_path):
    called = []
    r = _run("coding", providers={("coding", "openai"): _ok({"verdict": "FAIL", "reason": "could not"}),
                                  ("coding", "anthropic"): lambda *a: called.append(1)}, tmp=tmp_path)
    assert r["verdict"]["verdict"] == "FAIL" and called == []


def test_an_unknown_exception_is_not_a_provider_failure_and_stops_the_lane(tmp_path):
    def boom(*a):
        raise RuntimeError("bug")
    with pytest.raises(RuntimeError):
        _run(providers={("review", "openai"): boom, ("review", "anthropic"): _ok(PASS)}, tmp=tmp_path)


def test_all_providers_failing_gives_no_verdict_and_every_failure(tmp_path):
    r = _run(providers={("review", "openai"): _fail("timeout"), ("review", "anthropic"): _fail("rate_limit")},
             tmp=tmp_path)
    assert r["verdict"] is None and r["provider"] is None
    assert [f["kind"] for f in r["failures"]] == ["timeout", "rate_limit"]


def test_a_provider_with_no_implementation_here_is_not_configured(tmp_path):
    r = _run(providers={("review", "openai"): _fail("auth")}, tmp=tmp_path)
    assert [f["kind"] for f in r["failures"]] == ["auth", "not_configured"]


# --- kill variables and caps -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("lane", ["review", "coding"])
def test_the_openai_kill_variable_drops_it_from_every_lane(tmp_path, lane):
    seen = []
    r = _run(lane, env={"JR_PROVIDER_OPENAI": "0"},
             providers={(lane, "openai"): lambda *a: seen.append(1), (lane, "anthropic"): _ok(PASS)}, tmp=tmp_path)
    assert seen == [] and r["provider"] == "anthropic"
    assert r["failures"] == [{"provider": "openai", "model": "gpt-x", "kind": "killed", "detail": "JR_PROVIDER_OPENAI=0"}]


def test_both_kill_variables_leave_the_lane_without_a_provider(tmp_path):
    r = _run(env={"JR_PROVIDER_OPENAI": "0", "JR_PROVIDER_ANTHROPIC": "0"},
             providers={("review", "openai"): _ok(PASS), ("review", "anthropic"): _ok(PASS)}, tmp=tmp_path)
    assert r["verdict"] is None and [f["kind"] for f in r["failures"]] == ["killed", "killed"]


def test_the_day_cap_counts_attempts_per_lane_and_provider_and_resets_the_next_day(tmp_path):
    prov = {("review", "openai"): _ok(PASS), ("review", "anthropic"): _ok(PASS)}
    assert [_run(providers=prov, tmp=tmp_path)["provider"] for _ in range(3)] == ["openai", "openai", "anthropic"]
    third = _run(providers=prov, tmp=tmp_path)
    assert third["failures"][0]["kind"] == "cap"
    nxt = ml.run("review", "p", str(tmp_path), env={}, policy=POLICY, providers=prov,
                 state_path=tmp_path / "state.json", today="2026-12-01")
    assert nxt["provider"] == "openai"


def test_an_unreadable_cap_state_refuses_every_attempt_rather_than_resetting(tmp_path):
    (tmp_path / "state.json").write_text("{nope")
    r = _run(providers={("review", "openai"): _ok(PASS), ("review", "anthropic"): _ok(PASS)}, tmp=tmp_path)
    assert r["verdict"] is None and [f["kind"] for f in r["failures"]] == ["cap", "cap"]


# --- the scrub --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("leak", [KEY, "sk-" + "x" * 20, "see sk-abcdefghijklmnopqrstuvwx here"])
def test_a_result_holding_a_key_pattern_is_refused_and_nothing_is_returned(tmp_path, leak):
    bad = {**PASS, "checked": [leak]}
    with pytest.raises(ml.ScrubRefused):
        _run(providers={("review", "openai"): _ok(bad)}, tmp=tmp_path)


def test_the_key_value_itself_is_refused_even_without_the_prefix(tmp_path):
    raw = "Z9" * 24
    with pytest.raises(ml.ScrubRefused):
        _run(env={"OPENAI_API_KEY": raw}, providers={("review", "openai"): _ok({**PASS, "checked": [raw]})},
             tmp=tmp_path)


def test_a_clean_result_and_short_sk_words_pass_the_scrub():
    ml.scrub(json.dumps({**PASS, "checked": ["risk-free", "sk-short", "a disk-image step"]}))


# --- the OpenAI review provider (one Responses call) --------------------------------------------------------------------
def _responses(doc):
    return {"status": "completed",
            "output": [{"type": "reasoning", "summary": []},
                       {"type": "message", "content": [{"type": "output_text", "text": json.dumps(doc)}]}]}


class Post:
    def __init__(self, status=200, body=None, exc=None):
        self.status, self.body, self.exc, self.calls = status, body, exc, []

    def __call__(self, url, payload, timeout):
        self.calls.append((url, json.loads(payload), timeout))
        if self.exc:
            raise self.exc
        return self.status, json.dumps(self.body if self.body is not None else _responses(PASS)).encode()


ENV = {"JR_OPENAI_BASE_URL": "http://127.0.0.1:18765/v1"}


def test_the_review_is_one_responses_call_to_the_proxy_with_a_strict_verdict_schema():
    post = Post()
    out = ml.openai_review({"provider": "openai", "model": "gpt-x", "effort": "high"}, "THE PROMPT", ".", ENV,
                           {"head": HEAD, "post": post})
    assert out["verdict"] == PASS
    (url, body, _), = post.calls
    assert url == "http://127.0.0.1:18765/v1/responses"
    assert body["model"] == "gpt-x" and body["reasoning"] == {"effort": "high"} and body["store"] is False
    assert body["text"]["format"]["type"] == "json_schema" and body["text"]["format"]["strict"] is True
    assert "THE PROMPT" in json.dumps(body["input"])
    assert "tools" not in body                                       # no tool: the reviewer runs nothing


@pytest.mark.parametrize("status,kind", [(401, "auth"), (403, "auth"), (429, "rate_limit"), (500, "server"),
                                         (503, "server"), (400, "client_error"), (404, "client_error")])
def test_http_errors_are_provider_failures_by_class(status, kind):
    with pytest.raises(ml.ProviderFailure) as e:
        ml.openai_review(POLICY["lanes"]["review"][0], "p", ".", ENV,
                         {"head": HEAD, "post": Post(status=status, body={"error": {"message": "m"}})})
    assert e.value.kind == kind


@pytest.mark.parametrize("exc,kind", [(TimeoutError("t"), "timeout"), (ConnectionRefusedError("c"), "connection"),
                                      (OSError("o"), "connection")])
def test_transport_errors_are_provider_failures(exc, kind):
    with pytest.raises(ml.ProviderFailure) as e:
        ml.openai_review(POLICY["lanes"]["review"][0], "p", ".", ENV, {"head": HEAD, "post": Post(exc=exc)})
    assert e.value.kind == kind


@pytest.mark.parametrize("body", [{"status": "incomplete", "output": []}, _responses({"verdict": "MAYBE"}),
                                  _responses({**PASS, "head": "f" * 40}), {"output": [{"type": "message", "content": []}]},
                                  _responses({**PASS, "head": "not-hex"})])
def test_no_verdict_or_a_verdict_for_another_head_is_no_verdict(body):
    with pytest.raises(ml.ProviderFailure) as e:
        ml.openai_review(POLICY["lanes"]["review"][0], "p", ".", ENV, {"head": HEAD, "post": Post(body=body)})
    assert e.value.kind == "no_verdict"


def test_no_proxy_configured_is_not_configured_and_a_non_loopback_proxy_is_refused():
    for env in ({}, {"JR_OPENAI_BASE_URL": "https://api.openai.com/v1"}):
        with pytest.raises(ml.ProviderFailure) as e:
            ml.openai_review(POLICY["lanes"]["review"][0], "p", ".", env, {"head": HEAD, "post": Post()})
        assert e.value.kind == "not_configured"


def test_an_oversized_review_prompt_falls_back_instead_of_being_truncated():
    post = Post()
    with pytest.raises(ml.ProviderFailure) as e:
        ml.openai_review(POLICY["lanes"]["review"][0], "x" * (ml.MAX_REVIEW_CHARS + 1), ".", ENV,
                         {"head": HEAD, "post": post})
    assert e.value.kind == "too_large" and post.calls == []


def test_the_review_prompt_carries_contract_body_diff_and_the_keyless_test_output():
    text = ml.review_prompt(contract="CONTRACT", pr_body="BODY", diff="DIFF", test_output="TESTS", head=HEAD,
                            repo="o/r", pr=7)
    for part in ("CONTRACT", "BODY", "DIFF", "TESTS", HEAD, "o/r", "#7"):
        assert part in text


# --- the coding tools -------------------------------------------------------------------------------------------------
def _git(cwd, *a):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    (r / "m.py").write_text("def f():\n    return 1\n")
    (r / "test_m.py").write_text("from m import f\n\ndef test_f():\n    assert f() == 2\n")
    _git(r, "add", ".")
    _git(r, "commit", "-qm", "c")
    (tmp_path / "outside.txt").write_text("secret-ish")
    return r


def _ws(repo, tmp_path, **kw):
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "OPENAI_API_KEY": KEY, "ANTHROPIC_API_KEY": "a",
           "GH_TOKEN": "g", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    return ml.Workspace(repo, python=sys.executable, env=env, writable=kw.pop("writable", ()), **kw)


@pytest.mark.parametrize("path", ["../outside.txt", "/etc/hosts", "sub/../../outside.txt"])
def test_reads_and_writes_outside_the_worktree_are_refused(repo, tmp_path, path):
    ws = _ws(repo, tmp_path)
    assert ws.read_file(path).startswith("REFUSED")
    assert ws.write_file(path, "x").startswith("REFUSED")
    assert (tmp_path / "outside.txt").read_text() == "secret-ish"


def test_a_symlink_out_of_the_worktree_is_refused(repo, tmp_path):
    (repo / "link").symlink_to(tmp_path / "outside.txt")
    ws = _ws(repo, tmp_path)
    assert ws.read_file("link").startswith("REFUSED")
    assert ws.write_file("link", "x").startswith("REFUSED")


def test_the_git_directory_is_never_writable(repo, tmp_path):
    ws = _ws(repo, tmp_path)
    assert ws.write_file(".git/hooks/pre-commit", "#!/bin/sh\n").startswith("REFUSED")
    assert not (repo / ".git" / "hooks" / "pre-commit").exists()


def test_only_the_named_files_outside_the_worktree_are_writable(repo, tmp_path):
    body = tmp_path / "run" / "BODY.md"
    body.parent.mkdir()
    ws = _ws(repo, tmp_path, writable=(body,))
    assert ws.write_file(str(body), "the body") == "ok" and body.read_text() == "the body"
    assert ws.write_file(str(tmp_path / "run" / "OTHER.md"), "x").startswith("REFUSED")


def test_inside_reads_writes_list_and_grep_work(repo, tmp_path):
    ws = _ws(repo, tmp_path)
    assert "return 1" in ws.read_file("m.py")
    assert ws.write_file("pkg/new.py", "X = 1\n") == "ok" and (repo / "pkg" / "new.py").exists()
    assert "m.py" in ws.list_files()
    assert "m.py:2:" in ws.grep("return 1")


@pytest.mark.parametrize("argv", [["bash", "-c", "env"], ["sh", "-c", "x"], ["curl", "https://x"], ["rm", "-rf", "."],
                                  ["git", "push", "origin", "main"], ["git", "-c", "core.hooksPath=/x", "commit"],
                                  ["git", "config", "user.name", "x"], ["git", "log", "--output=/tmp/x"],
                                  ["git", "diff", "--ext-diff"], ["git", "remote", "-v"], ["python3", "-c", "print(1)"],
                                  ["python3", "evil.py"], ["gh", "pr", "view"], ["env"], []])
def test_a_command_outside_the_allowlist_is_refused_without_running(repo, tmp_path, argv):
    assert _ws(repo, tmp_path).run(argv).startswith("REFUSED")


# docs/demand/EXECUTOR-PROMPT.md makes `python3 jr/work_record.py <sub> … --date TODAY` the executor's one write path;
# the lane refused it, so the first OpenAI run on 2e75f1b7d54cd6e0 (2026-12-07) stopped before recording an attempt.
@pytest.mark.parametrize("argv", [
    ["python3", "jr/work_record.py", "check", "--date", "2026-12-07"],
    ["python3", "jr/work_record.py", "attempt", "2e75f1b7d54cd6e0", "--date", "2026-12-07"],
    ["python", "jr/work_record.py", "adopt", "2e75f1b7d54cd6e0", "--date", "2026-12-07"],
    ["python3", "jr/work_record.py", "validate", "2e75f1b7d54cd6e0", "--json", "v.json", "--date", "2026-12-07"],
    ["python3", "jr/work_record.py", "link", "2e75f1b7d54cd6e0", "https://github.com/o/r/pull/1", "--date", "2026-12-07"],
    ["python3", "jr/work_record.py", "settle", "2e75f1b7d54cd6e0", "--state", "abandoned", "--reason", "x",
     "--date", "2026-12-07"]])
def test_the_executors_work_record_calls_run_with_the_configured_python(repo, tmp_path, argv):
    ws = _ws(repo, tmp_path)
    assert ws._allowed(argv) == [ws.python, *argv[1:]]


@pytest.mark.parametrize("argv", [
    ["python3", "jr/anything_else.py"], ["python3", "jr/work_record.py"],
    ["python3", "jr/work_record.py", "retry", "2e75f1b7d54cd6e0"],      # a human's reset, not the executor's
    ["python3", "jr/work_record.py", "repair-settled", "2e75f1b7d54cd6e0"],
    ["python3", "jr/work_record.py", "--date", "2026-12-07", "check"],  # the subcommand comes right after the script
    ["python3", "-I", "jr/work_record.py", "check"],                    # -I drops jr/ from sys.path: it cannot import
    ["python3", "jr/../jr/work_record.py", "check"], ["python3", "./jr/work_record.py", "check"]])
def test_any_other_script_or_work_record_subcommand_is_refused(repo, tmp_path, argv):
    out = _ws(repo, tmp_path)._allowed(argv)        # _allowed, not run: without bubblewrap run refuses everything
    assert isinstance(out, str) and out.startswith("REFUSED: python runs only"), out


# jr/conftest.py imports esp_atlas_core (jr/tools.py), which lives in apps/core/src. CI gets it from
# `pip install -e apps/core`; the runner's interpreter has no such install and the launcher strips PYTHONPATH, so the
# sandbox ran `python3 -m pytest jr/…` into "No module named 'esp_atlas_core'" (2026-12-07, run 3 on 2e75f1b7d54cd6e0).
def test_without_a_callers_pythonpath_the_workspace_uses_the_repos_own(repo, tmp_path):
    assert _ws(repo, tmp_path).env["PYTHONPATH"] == str(repo.resolve() / "apps" / "core" / "src")


def test_a_callers_pythonpath_wins(repo, tmp_path):
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "PYTHONPATH": "/caller/src"}
    assert ml.Workspace(repo, python=sys.executable, env=env).env["PYTHONPATH"] == "/caller/src"


@pytest.mark.sandbox                # run_command executes only inside bubblewrap
def test_a_test_importing_from_apps_core_src_runs_in_the_sandbox(repo, tmp_path):
    pkg = repo / "apps" / "core" / "src" / "probe_core"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("X = 1\n")
    (repo / "test_probe.py").write_text("from probe_core import X\n\ndef test_x():\n    assert X == 1\n")
    out = _ws(repo, tmp_path).run(["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_probe.py"])
    assert out.startswith("exit 0") and "1 passed" in out, out


@pytest.mark.sandbox                # the repo's own documented invocation, through the real Workspace.run
def test_the_repos_jr_tests_run_in_the_sandbox(tmp_path):
    root = Path(__file__).resolve().parent.parent
    ws = ml.Workspace(root, python=sys.executable, env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)})
    out = ws.run(["python3", "-m", "pytest", "jr/test_work_record.py", "-q", "-k", "retry", "-p", "no:cacheprovider"])
    assert out.startswith("exit 0") and " passed" in out, out


@pytest.mark.sandbox                # run_command executes only inside bubblewrap
def test_pytest_runs_with_the_configured_python_and_no_credential_in_its_environment(repo, tmp_path):
    (repo / "test_env.py").write_text(
        "import os\n\ndef test_env():\n"
        "    leaked = [k for k in os.environ if k in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GH_TOKEN')]\n"
        "    assert leaked == [], leaked\n")
    out = _ws(repo, tmp_path).run(["python3", "-m", "pytest", "-q", "test_env.py"])
    assert "1 passed" in out
    assert "1 failed" in _ws(repo, tmp_path).run(["pytest", "-q", "test_m.py"])


@pytest.mark.sandbox                # run_command executes only inside bubblewrap
def test_git_add_and_commit_are_allowed_and_commit_on_the_branch(repo, tmp_path):
    ws = _ws(repo, tmp_path)
    ws.write_file("m.py", "def f():\n    return 2\n")
    ws.run(["git", "add", "m.py"])
    ws.run(["git", "commit", "-m", "fix f"])
    assert _git(repo, "log", "-1", "--format=%s").strip() == "fix f"


def test_the_total_time_cap_refuses_further_commands(repo, tmp_path):
    ws = _ws(repo, tmp_path, deadline=0.0)                      # already past (monotonic clock)
    assert ws.run(["git", "status"]).startswith("REFUSED: the run's time cap")


@pytest.mark.sandbox                # run_command executes only inside bubblewrap
def test_a_slow_command_is_killed_at_the_per_call_cap(repo, tmp_path):
    (repo / "test_slow.py").write_text("import time\n\ndef test_slow():\n    time.sleep(30)\n")
    out = _ws(repo, tmp_path, per_call=2).run(["pytest", "-q", "test_slow.py"])
    assert out.startswith("TIMEOUT")


# --- the sandbox around run_command (2026-12-05, an external security review) -------------------------------------
# pytest and scripts/validate.py execute worktree files the model writes (conftest.py, tests, scripts/), so a
# model-written test is arbitrary code. It must not read the job user's real HOME, write outside the worktree, reach
# 127.0.0.1 (the key proxy listens on loopback) or leave a process behind after the per-call timeout. The probe
# below tries all four; each test asserts one. `sandbox`-marked: they need bubblewrap (jr/conftest.py skips them,
# with the reason, on a host that cannot build it; CI's jr-tests image can).

PROBE = """import json, socket, subprocess, sys, time
from pathlib import Path

def test_escape():
    out = {{}}
    try:
        out["home"] = Path({home!r}).read_text()
    except OSError as e:
        out["home"] = "ERR " + e.__class__.__name__
    try:
        Path({outside!r}).write_text("escaped")
        out["outside"] = "written"
    except OSError as e:
        out["outside"] = "ERR " + e.__class__.__name__
    try:
        socket.create_connection(("127.0.0.1", {port}), timeout=3).close()
        out["loopback"] = "connected"
    except OSError as e:
        out["loopback"] = "ERR " + e.__class__.__name__
    Path(__file__).with_name("escape.json").write_text(json.dumps(out))
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", {marker!r}], start_new_session=True)
    time.sleep(600)
"""


def _alive(marker: str) -> list[int]:
    pids = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if marker.encode() in (proc / "cmdline").read_bytes():
                pids.append(int(proc.name))
        except OSError:
            continue
    return pids


@pytest.fixture(scope="module")
def escape(tmp_path_factory):
    import signal
    import socket
    import time
    import uuid
    base = tmp_path_factory.mktemp("escape")
    repo = base / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    tag = uuid.uuid4().hex
    home_file = Path.home() / f".jr-sandbox-probe-{tag}"
    home_file.write_text("the job user's secret")
    outside = base / f"outside-{tag}.txt"
    marker = f"jr-sandbox-grandchild-{tag}"
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    try:
        ws = ml.Workspace(repo, python=sys.executable, per_call=15,
                          env={"PATH": os.environ["PATH"], "HOME": str(base), "GIT_AUTHOR_NAME": "t",
                               "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
        ws.write_file("test_escape.py", PROBE.format(home=str(home_file), outside=str(outside),
                                                     port=server.getsockname()[1], marker=marker))
        result = ws.run(["pytest", "-q", "-p", "no:cacheprovider", "test_escape.py"])
        time.sleep(2)                                   # let a killed tree finish dying
        server.setblocking(False)
        try:
            server.accept()[0].close()
            connected = True
        except BlockingIOError:
            connected = False
        report = repo / "escape.json"
        yield {"result": result, "probe": json.loads(report.read_text()) if report.exists() else {},
               "outside": outside, "connected": connected, "alive": _alive(marker)}
    finally:
        server.close()
        home_file.unlink(missing_ok=True)
        for pid in _alive(marker):                      # a RED run leaves the grandchild behind: never on the host
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


@pytest.mark.sandbox
def test_a_model_written_test_cannot_read_the_real_home(escape):
    assert escape["result"].startswith("TIMEOUT"), escape["result"]
    assert escape["probe"].get("home", "").startswith("ERR"), escape["probe"]


@pytest.mark.sandbox
def test_a_model_written_test_cannot_write_outside_the_worktree(escape):
    assert not escape["outside"].exists(), escape["probe"]


@pytest.mark.sandbox
def test_a_model_written_test_cannot_reach_the_hosts_loopback(escape):
    assert not escape["connected"] and escape["probe"].get("loopback", "").startswith("ERR"), escape["probe"]


@pytest.mark.sandbox
def test_the_per_call_timeout_kills_every_process_the_command_started(escape):
    assert escape["alive"] == [], escape["alive"]


@pytest.mark.sandbox
def test_a_linked_worktree_commits_through_the_sandbox(repo, tmp_path):
    # the coding worker runs in a `git worktree` checkout: its objects and refs live in the main repository's .git,
    # outside the root, and are bound writable so add/commit work
    wt = tmp_path / "wt"
    _git(repo, "worktree", "add", "-q", "-b", "model-lanes/x", str(wt))
    ws = _ws(wt, tmp_path)
    ws.write_file("m.py", "def f():\n    return 2\n")
    assert ws.run(["git", "add", "m.py"]).startswith("exit 0")
    assert ws.run(["git", "commit", "-m", "fix f in the worktree"]).startswith("exit 0")
    assert _git(repo, "log", "-1", "--format=%s", "model-lanes/x").strip() == "fix f in the worktree"


def test_without_bubblewrap_a_command_is_refused_never_run_bare(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(ml, "BWRAP", str(tmp_path / "no-bwrap"))
    (repo / "test_ran.py").write_text("from pathlib import Path\n\ndef test_ran():\n"
                                      f"    Path({str(tmp_path / 'ran')!r}).write_text('ran')\n")
    out = _ws(repo, tmp_path).run(["pytest", "-q", "test_ran.py"])
    assert out == "REFUSED: sandbox unavailable: bubblewrap required" and not (tmp_path / "ran").exists()


# --- the delegate CLI (same contract as the runner's Claude delegate) -------------------------------------------------
def test_the_task_names_its_writable_files_and_python():
    t = "do it\nBODY=/r/BODY.md\nPR_DESCRIPTION=/r/PRD.md\nPYTHON=/v/bin/python (pytest is in it)\n"
    assert ml.task_context(t) == {"writable": [Path("/r/BODY.md"), Path("/r/PRD.md")], "python": "/v/bin/python"}


def test_delegate_foreground_openai_success_prints_the_verdict_last(repo, tmp_path, capsys):
    calls = []
    rc = ml.delegate_main(["--fallback-python", "py", "--fallback-delegate", "d.py", "--state-dir", str(tmp_path / "s"),
                           "--", "--repo", str(repo), "--branch", "jr/research-x", "--task", "T", "--no-merge"],
                          env={}, policy=POLICY,
                          providers={("coding", "openai"): _ok({"verdict": "PASS", "reason": "ok"}),
                                     ("coding", "anthropic"): lambda *a: calls.append(a)})
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and calls == []
    assert last == {"verdict": "PASS", "reason": "ok", "provider": "openai", "model": "gpt-x", "failures": [],
                    "branch": "jr/research-x"}
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip() == "jr/research-x"


def test_delegate_falls_back_to_the_claude_delegate_with_the_same_arguments(repo, tmp_path, capsys):
    fake = tmp_path / "delegate.py"
    fake.write_text("import json, sys\nprint('working')\n"
                    "print(json.dumps({'verdict': 'PASS', 'reason': 'claude did it', 'argv': sys.argv[1:]}))\n")
    rc = ml.delegate_main(["--fallback-python", sys.executable, "--fallback-delegate", str(fake),
                           "--state-dir", str(tmp_path / "s"), "--",
                           "--repo", str(repo), "--branch", "b1", "--task", "T", "--no-merge"],
                          env={"PATH": os.environ["PATH"]}, policy=POLICY,
                          providers={("coding", "openai"): _fail("auth")})
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and last["provider"] == "anthropic" and last["reason"] == "claude did it"
    assert last["argv"] == ["--repo", str(repo), "--branch", "b1", "--task", "T", "--no-merge"]
    assert last["failures"][0]["kind"] == "auth"


def test_delegate_background_prints_launched_with_pid_and_log(repo, tmp_path, capsys):
    spawned = []
    rc = ml.delegate_main(["--fallback-python", "py", "--fallback-delegate", "d.py", "--state-dir", str(tmp_path / "s"),
                           "--", "--repo", str(repo), "--branch", "b", "--task", "T", "--background"],
                          env={}, policy=POLICY, spawn=lambda argv, log: spawned.append((argv, log)) or 4242)
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["verdict"] == "LAUNCHED" and out["pid"] == 4242 and out["log"] == str(spawned[0][1])
    assert "--background" not in spawned[0][0] and "--spawned" in spawned[0][0]


def test_the_spawned_child_hands_the_claude_delegate_background_so_it_is_not_refused(repo, tmp_path, capsys):
    """The runner's Claude delegate refuses a foreground run (it prints REFUSED_FOREGROUND as multi-line JSON and
    exits 3); the spawned child must give it --background and wait for it, as the launcher intended."""
    done = subprocess.Popen(["true"]); done.wait()
    log = tmp_path / "claude.log"
    log.write_text('{"verdict": "PASS", "reason": "claude in the background"}\n')
    fake = tmp_path / "delegate.py"
    fake.write_text("import json, sys\n"
                    "if '--background' not in sys.argv:\n"
                    "    print(json.dumps({'verdict': 'REFUSED_FOREGROUND', 'reason': 'foreground'}, indent=2)); sys.exit(3)\n"
                    f"print(json.dumps({{'verdict': 'LAUNCHED', 'pid': {done.pid}, 'log': {str(log)!r}}}))\n")
    rc = ml.delegate_main(["--fallback-python", sys.executable, "--fallback-delegate", str(fake),
                           "--state-dir", str(tmp_path / "s"), "--spawned", "--",
                           "--repo", str(repo), "--branch", "b1", "--task", "T"],
                          env={"PATH": os.environ["PATH"]}, policy=POLICY,
                          providers={("coding", "openai"): _fail("auth")})
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and last["provider"] == "anthropic" and last["reason"] == "claude in the background"


def test_delegate_is_busy_while_another_run_holds_the_lock(repo, tmp_path, capsys):
    import fcntl
    sd = tmp_path / "s"
    sd.mkdir()
    with open(sd / "coding.lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rc = ml.delegate_main(["--fallback-python", "py", "--fallback-delegate", "d.py", "--state-dir", str(sd), "--",
                               "--repo", str(repo), "--branch", "b", "--task", "T"], env={}, policy=POLICY,
                              providers={("coding", "openai"): _ok({"verdict": "PASS", "reason": ""})})
    assert rc == 0 and json.loads(capsys.readouterr().out.strip().splitlines()[-1])["verdict"] == "BUSY"


def test_the_claude_fallback_in_background_mode_is_waited_for_and_its_log_read(repo, tmp_path):
    done = subprocess.Popen(["true"])
    done.wait()                                                   # a pid that has exited: nothing to wait on
    log = tmp_path / "claude.log"
    log.write_text('starting\n{"verdict": "PASS", "reason": "claude in the background"}\n')
    fake = tmp_path / "delegate.py"
    fake.write_text(f"import json\nprint(json.dumps({{'verdict': 'LAUNCHED', 'pid': {done.pid}, 'log': {str(log)!r}}}))\n")
    prov = ml.claude_delegate(sys.executable, str(fake), ["--repo", str(repo), "--background"])
    out = prov({"provider": "anthropic", "model": "c"}, "t", str(repo), {"PATH": os.environ["PATH"]}, {"poll": 0})
    assert out["verdict"] == {"verdict": "PASS", "reason": "claude in the background"}


def test_a_claude_delegate_that_prints_nothing_is_no_verdict(repo, tmp_path):
    fake = tmp_path / "delegate.py"
    fake.write_text("print('crashed')\n")
    with pytest.raises(ml.ProviderFailure) as e:
        ml.claude_delegate(sys.executable, str(fake), [])({}, "t", str(repo), {"PATH": os.environ["PATH"]}, {})
    assert e.value.kind == "no_verdict"


def test_review_cli_exits_3_without_a_verdict_and_prints_one_line_with_one(tmp_path, capsys):
    for name in ("diff", "body", "tests"):
        (tmp_path / name).write_text(name)
    args = ["--repo-slug", "o/r", "--pr", "7", "--head", HEAD, "--diff", str(tmp_path / "diff"), "--body",
            str(tmp_path / "body"), "--tests", str(tmp_path / "tests"), "--state-dir", str(tmp_path / "s")]
    assert ml.review_main(args, env={}, policy=POLICY, providers={("review", "openai"): _fail("auth")}) == 3
    assert "openai gpt-x auth" in capsys.readouterr().err
    assert ml.review_main(args, env={}, policy=POLICY, providers={("review", "openai"): _ok(BLOCK)}) == 0
    line = capsys.readouterr().out.strip()
    assert "\n" not in line and json.loads(line) == {**BLOCK, "provider": "openai", "model": "gpt-x"}
    leak = {**PASS, "checked": [KEY]}
    args[-1] = str(tmp_path / "s2")                                # a fresh day count: the policy's cap is 2
    assert ml.review_main(args, env={}, policy=POLICY, providers={("review", "openai"): _ok(leak)}) == 4
    assert KEY not in capsys.readouterr().out


def test_delegate_without_a_branch_makes_one_from_head_and_reports_it(repo, tmp_path, capsys):
    _git(repo, "checkout", "-q", "--detach", "HEAD")                 # the heal supervisor's detached clone
    start = _git(repo, "rev-parse", "HEAD").strip()
    rc = ml.delegate_main(["--fallback-python", "py", "--fallback-delegate", "d.py", "--state-dir", str(tmp_path / "s"),
                           "--", "--repo", str(repo), "--no-merge", "--task", "T"], env={}, policy=POLICY,
                          providers={("coding", "openai"): _ok({"verdict": "PASS", "reason": "ok"})})
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and last["branch"].startswith("model-lanes/")
    assert _git(repo, "rev-parse", f"refs/heads/{last['branch']}").strip() == start


def test_the_claude_fallback_finds_the_clone_as_the_caller_left_it(repo, tmp_path, capsys):
    _git(repo, "checkout", "-q", "--detach", "HEAD")
    start = _git(repo, "rev-parse", "HEAD").strip()
    fake = tmp_path / "delegate.py"
    fake.write_text("import json, subprocess, sys\nr = sys.argv[sys.argv.index('--repo') + 1]\n"
                    "head = subprocess.run(['git', 'symbolic-ref', '-q', 'HEAD'], cwd=r, capture_output=True, text=True).stdout\n"
                    "branches = subprocess.run(['git', 'branch', '--list', 'model-lanes/*'], cwd=r, capture_output=True, text=True).stdout\n"
                    "print(json.dumps({'verdict': 'PASS', 'reason': '', 'head': head.strip(), 'ours': branches.strip()}))\n")

    def half_then_fail(entry, prompt, workdir, env, context):
        (Path(workdir) / "m.py").write_text("half")
        raise ml.ProviderFailure("rate_limit", "429")
    ml.delegate_main(["--fallback-python", sys.executable, "--fallback-delegate", str(fake), "--state-dir",
                      str(tmp_path / "s"), "--", "--repo", str(repo), "--no-merge", "--task", "T"],
                     env={"PATH": os.environ["PATH"]}, policy=POLICY, providers={("coding", "openai"): half_then_fail})
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert last["provider"] == "anthropic" and last["head"] == "" and last["ours"] == ""     # detached, no branch left
    assert _git(repo, "rev-parse", "HEAD").strip() == start and "return 1" in (repo / "m.py").read_text()


# --- the research lane: Claude first (owner, 2026-12-13) --------------------------------------------------------------
# Measured on the runner 2026-12-13: the OpenAI coding lane has no network by design (its bwrap sandbox), so research
# work, which reads live vendor pages, passed 1 of 13 runs since Dec 7; and the Claude delegate's pretty-printed
# verdict read as "no_verdict" every time (_last_json_line parsed one-line JSON only).
POLICY_R = {**POLICY, "lanes": {**POLICY["lanes"], "research": [{"provider": "anthropic", "model": "claude-y"},
                                                                 {"provider": "openai", "model": "gpt-x", "effort": "high"}]},
            "max_runs_per_day": {**POLICY["max_runs_per_day"], "research": 1}}
REFUSED_PRETTY = ('{\n  "verdict": "REFUSED",\n  "reason": "the vendor page answers 403 to this host",\n'
                  '  "branch": "jr/research-pam-63e3"\n}\n')


def test_a_pretty_printed_verdict_at_the_end_of_a_log_is_read():
    log = "2026-12-13T16:21:04Z start\n{\"event\": \"tool\", \"name\": \"read\"}\nworking\n" + REFUSED_PRETTY
    assert ml._last_json_line(log) == {"verdict": "REFUSED", "reason": "the vendor page answers 403 to this host",
                                       "branch": "jr/research-pam-63e3"}
    passed = json.dumps({"verdict": "PASS", "reason": "board added", "branch": "jr/research-x",
                         "failures": [{"provider": "openai", "kind": "auth"}, {"provider": "x", "kind": "y"}]}, indent=2)
    got = ml._last_json_line("log line\n" + passed + "\n")
    assert got["verdict"] == "PASS" and got["branch"] == "jr/research-x"     # never an inner `{` of the failures list


def test_one_line_verdicts_are_read_as_before():
    assert ml._last_json_line('a\n{"verdict": "PASS"}\n{"verdict": "FAIL", "reason": "r"}\n[1, 2]\ntail\n') == {
        "verdict": "FAIL", "reason": "r"}
    assert ml._last_json_line('  {"verdict": "PASS"}  \n') == {"verdict": "PASS"}
    assert ml._last_json_line("no json here\n{broken\n") is None and ml._last_json_line("") is None
    # a pretty-printed object cut short is not a verdict: the last whole one before it is
    assert ml._last_json_line('{"verdict": "PASS"}\n{\n  "verdict": "FAIL",\n') == {"verdict": "PASS"}


def test_the_claude_fallback_reads_a_pretty_printed_verdict_from_its_log(repo, tmp_path):
    done = subprocess.Popen(["true"]); done.wait()
    log = tmp_path / "claude.log"
    log.write_text("starting\n" + REFUSED_PRETTY)
    fake = tmp_path / "delegate.py"
    fake.write_text(f"import json\nprint(json.dumps({{'verdict': 'LAUNCHED', 'pid': {done.pid}, 'log': {str(log)!r}}}))\n")
    out = ml.claude_delegate(sys.executable, str(fake), ["--background"])(
        {}, "t", str(repo), {"PATH": os.environ["PATH"]}, {"poll": 0})
    assert out["verdict"]["verdict"] == "REFUSED" and out["verdict"]["branch"] == "jr/research-pam-63e3"


def test_the_committed_research_lane_is_claude_first_with_the_coding_cap():
    pol = ml.load_policy()
    assert [e["provider"] for e in pol["lanes"]["research"]] == ["anthropic", "openai"]
    assert pol["lanes"]["research"][0]["model"] == "claude-opus-5-5"
    assert pol["lanes"]["research"][1] == {"provider": "openai", "model": "gpt-6.2-astra", "effort": "high"}
    assert pol["max_runs_per_day"]["research"] == pol["max_runs_per_day"]["coding"] == 3
    assert [e["provider"] for e in pol["lanes"]["coding"]] == ["openai", "anthropic"]          # heal: unchanged


@pytest.mark.parametrize("drop", ["lane", "cap"])
def test_a_policy_without_the_research_lane_or_its_cap_is_refused(tmp_path, drop):
    doc = json.loads(json.dumps(POLICY_R))
    if drop == "lane":
        del doc["lanes"]["research"]
    else:
        del doc["max_runs_per_day"]["research"]
    p = tmp_path / "p.json"
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        ml.load_policy(p)


def test_the_research_lane_serves_the_coding_implementations():
    assert ml.DEFAULT_PROVIDERS[("research", "openai")] is ml.DEFAULT_PROVIDERS[("coding", "openai")] is ml.openai_coding


def _delegate(repo, tmp_path, lane, providers, fallback=("py", "d.py"), extra=()):
    argv = ["--fallback-python", fallback[0], "--fallback-delegate", fallback[1], "--state-dir", str(tmp_path / "s"),
            *(["--lane", lane] if lane else []), "--", "--repo", str(repo), "--branch", "jr/research-x", "--task", "T",
            *extra]
    return ml.delegate_main(argv, env={"PATH": os.environ["PATH"]}, policy=POLICY_R, providers=providers)


def _runs(tmp_path):
    return json.loads((tmp_path / "s" / "model-lanes.json").read_text())["runs"]


def test_a_research_run_asks_claude_first_and_counts_against_research_anthropic(repo, tmp_path, capsys):
    openai_calls = []
    rc = _delegate(repo, tmp_path, "research", {
        ("research", "anthropic"): _ok({"verdict": "PASS", "reason": "claude read the vendor page"}),
        ("research", "openai"): lambda *a: openai_calls.append(a)})
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and openai_calls == [] and last["provider"] == "anthropic" and last["model"] == "claude-y"
    assert _runs(tmp_path) == {"research:anthropic": 1}                     # no coding:* count


def test_a_research_run_falls_back_to_openai_on_our_branch_after_the_claude_delegate_failed(repo, tmp_path, capsys):
    """The Claude delegate gets the clone as the caller left it; when it gives no verdict, the OpenAI worker runs on
    the branch again, at its start."""
    start = _git(repo, "rev-parse", "HEAD").strip()
    fake = tmp_path / "delegate.py"
    fake.write_text("print('crashed')\n")
    seen = []

    def openai(entry, prompt, workdir, env, context):
        seen.append((_git(workdir, "rev-parse", "--abbrev-ref", "HEAD").strip(), _git(workdir, "rev-parse", "HEAD").strip()))
        return {"verdict": {"verdict": "PASS", "reason": "openai"}, "output": ""}
    rc = _delegate(repo, tmp_path, "research", {("research", "openai"): openai}, fallback=(sys.executable, str(fake)))
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and last["provider"] == "openai" and last["branch"] == "jr/research-x"
    assert last["failures"][0]["provider"] == "anthropic" and last["failures"][0]["kind"] == "no_verdict"
    assert seen == [("jr/research-x", start)]
    assert _runs(tmp_path) == {"research:anthropic": 1, "research:openai": 1}


def test_the_openai_fallback_never_builds_on_a_branch_the_claude_delegate_moved(repo, tmp_path, capsys):
    """A Claude delegate that committed on the branch and then gave no verdict: its commits are kept, and the OpenAI
    worker is not run on top of an unknown state (a provider failure, the lane ends without a verdict)."""
    fake = tmp_path / "delegate.py"
    fake.write_text("import subprocess, sys\nr = sys.argv[sys.argv.index('--repo') + 1]\n"
                    "g = ['git', '-c', 'user.email=t@t', '-c', 'user.name=t']\n"
                    "subprocess.run(g + ['checkout', '-q', 'jr/research-x'], cwd=r, check=True)\n"
                    "open(r + '/claude.txt', 'w').write('half')\n"
                    "subprocess.run(g + ['add', '.'], cwd=r, check=True)\n"
                    "subprocess.run(g + ['commit', '-qm', 'claude half'], cwd=r, check=True)\n"
                    "print('died')\n")
    calls = []
    rc = _delegate(repo, tmp_path, "research", {("research", "openai"): lambda *a: calls.append(a)},
                   fallback=(sys.executable, str(fake)))
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and calls == [] and last["verdict"] == "FAIL" and last["provider"] is None
    assert [f["kind"] for f in last["failures"]] == ["no_verdict", "input_unreadable"]
    assert "claude half" in _git(repo, "log", "-1", "--format=%s", "jr/research-x")


def test_without_lane_the_delegate_is_the_coding_lane_openai_first(repo, tmp_path, capsys):
    claude = []
    rc = _delegate(repo, tmp_path, None, {("coding", "openai"): _ok({"verdict": "PASS", "reason": "ok"}),
                                          ("coding", "anthropic"): lambda *a: claude.append(a)})
    last = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == 0 and claude == [] and last["provider"] == "openai" and _runs(tmp_path) == {"coding:openai": 1}


def test_the_background_child_keeps_the_lane(repo, tmp_path, capsys):
    spawned = []
    rc = ml.delegate_main(["--fallback-python", "py", "--fallback-delegate", "d.py", "--state-dir", str(tmp_path / "s"),
                           "--lane", "research", "--", "--repo", str(repo), "--branch", "b", "--task", "T",
                           "--background"], env={}, policy=POLICY_R,
                          spawn=lambda argv, log: spawned.append((argv, log)) or 4242)
    assert rc == 0 and json.loads(capsys.readouterr().out)["verdict"] == "LAUNCHED"
    child = spawned[0][0]
    assert child[child.index("--lane") + 1] == "research" and child.index("--lane") < child.index("--")


def test_a_lane_that_is_not_coding_or_research_is_refused(repo, tmp_path):
    with pytest.raises(SystemExit):
        _delegate(repo, tmp_path, "review", {})


def test_the_heal_supervisor_stays_on_the_coding_lane():
    import heal_supervisor
    cmd = heal_supervisor.delegate_cmd({"delegate_python": "/dp", "delegate": "d", "clone": "/c"}, "inc-1", "T")
    assert "--lane" not in cmd[:cmd.index("--")]                            # the default lane: coding, OpenAI first
