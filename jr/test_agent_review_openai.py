"""jr/agent_review.py on the runner, OpenAI first (SPEC-model-providers.md, amendment 2026-11-30).

The OpenAI review (jr/model_lanes.py: one Responses call through the key proxy) answers first. Only on a recorded
provider failure does the PR go to the Claude delegate, exactly as before; a BLOCK is final. Every posted verdict
names its provider and model, and a delegate verdict carries the OpenAI failure that sent it there. The PR's touched
tests run with no credential in their environment before the call."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import agent_review as ar
import model_lanes as ml
from test_agent_review import HEAD, FakeGh, delegate_answering, fake_git, pr, verdict

NOW = __import__("test_agent_review").NOW


def run(gh, delegate, model_review, state=None, **kw):
    fake_git.calls = []
    return ar.run_once(gh=gh, git=fake_git, delegate=delegate, slug="o/r", now=NOW, state=state or {},
                       prompt="REVIEW TASK", model_review=model_review, **kw)


def answered(v, provider="openai", model="gpt-6.2-astra", failures=()):
    def mr(number, head, wt):
        mr.seen = (number, head, wt)
        return {"verdict": {**v, "provider": provider, "model": model} if v else None,
                "provider": provider if v else None, "model": model if v else None, "failures": list(failures)}
    return mr


def _json_of(comment_body):
    return json.loads(comment_body.split("```json")[-1].split("```")[0].replace("\\u0060", "`"))


def test_openai_answers_first_and_the_comment_names_provider_and_model():
    gh = FakeGh([pr(5)])
    delegate = delegate_answering({"verdict": "PASS"}, verdict("BLOCK"))
    delegate.seen = None
    rep = run(gh, delegate, answered(verdict("PASS")))
    assert rep["outcome"] == "reviewed" and rep["verdict"] == "PASS" and rep["provider"] == "openai"
    assert delegate.seen is None                                   # the Claude delegate never ran
    body = next(c for c in gh.writes() if c[:2] == ("pr", "comment"))[-1]
    doc = _json_of(body)
    assert doc["provider"] == "openai" and doc["model"] == "gpt-6.2-astra" and doc["lane"] == "runner"
    assert "openai gpt-6.2-astra" in body.splitlines()[1]


def test_an_openai_block_is_final():
    gh = FakeGh([pr(5)])
    delegate = delegate_answering({"verdict": "PASS"}, verdict("PASS"))
    delegate.seen = None
    rep = run(gh, delegate, answered(verdict("BLOCK", findings=[{"file": "a", "summary": "s", "failure": "f"}])))
    assert rep["verdict"] == "BLOCK" and delegate.seen is None


def test_an_openai_provider_failure_goes_to_the_delegate_and_the_comment_records_why():
    gh = FakeGh([pr(5)])
    fail = [{"provider": "openai", "model": "gpt-6.2-astra", "kind": "rate_limit", "detail": "429"}]
    rep = run(gh, delegate_answering({"verdict": "PASS"}, verdict("PASS")), answered(None, failures=fail))
    assert rep["outcome"] == "reviewed" and rep["provider"] == "anthropic"
    doc = _json_of(next(c for c in gh.writes() if c[:2] == ("pr", "comment"))[-1])
    assert doc["provider"] == "anthropic" and doc["lane"] == "subscription"
    assert doc["failures"] == [{"provider": "openai", "kind": "rate_limit"}]


def test_a_down_delegate_after_an_openai_failure_still_labels_for_the_api_lane():
    gh = FakeGh([pr(5)])
    fail = [{"provider": "openai", "model": "m", "kind": "timeout", "detail": ""}]
    rep = run(gh, delegate_answering({"verdict": "FAIL", "reason": "HTTP 429 usage limit"}), answered(None, failures=fail))
    assert rep["outcome"] == "fallback_requested"


def test_no_openai_step_means_the_delegate_path_unchanged():
    gh = FakeGh([pr(5)])
    rep = run(gh, delegate_answering({"verdict": "PASS"}, verdict("PASS")), lambda n, h, wt: None)
    doc = _json_of(next(c for c in gh.writes() if c[:2] == ("pr", "comment"))[-1])
    assert rep["outcome"] == "reviewed" and doc["provider"] == "anthropic" and "failures" not in doc


def test_a_scrub_refusal_posts_nothing_and_does_not_shop_elsewhere():
    gh = FakeGh([pr(5)])
    delegate = delegate_answering({"verdict": "PASS"}, verdict("PASS"))
    delegate.seen = None

    def leaks(n, h, wt):
        raise ml.ScrubRefused("pattern")
    rep = run(gh, delegate, leaks)
    assert rep["outcome"] == "scrub_refused" and gh.writes() == [] and delegate.seen is None


def test_an_openai_verdict_for_another_head_is_not_posted_and_not_shopped():
    gh = FakeGh([pr(5)])
    delegate = delegate_answering({"verdict": "PASS"}, verdict("PASS"))
    delegate.seen = None
    rep = run(gh, delegate, answered(verdict("PASS", head="b" * 40)))
    assert rep["outcome"] == "stale_verdict" and gh.writes() == [] and delegate.seen is None


@pytest.mark.parametrize("extra,kept", [
    ({"provider": "openai", "model": "gpt-6.2-astra"}, {"provider": "openai", "model": "gpt-6.2-astra"}),
    ({"provider": "evil", "model": "x"}, {}),
    ({"provider": "anthropic", "model": "a b `c`"}, {"provider": "anthropic"}),
    ({"failures": [{"provider": "openai", "kind": "auth", "detail": "sk-xxx"}, {"provider": "x", "kind": "y"}, "z"]},
     {"failures": [{"provider": "openai", "kind": "auth"}]}),
])
def test_read_verdict_keeps_only_well_formed_provenance(extra, kept):
    v = ar.read_verdict({**verdict(), **extra})
    assert {k: v[k] for k in ("provider", "model", "failures") if k in v} == kept


def test_the_comment_cli_fills_the_provider_only_when_the_verdict_has_none(monkeypatch):
    calls = []
    monkeypatch.setattr(ar, "default_gh", lambda *a: calls.append(a) or "")
    ar.main(["comment", "--pr", "5", "--slug", "o/r", "--lane", "api", "--provider", "anthropic", "--model",
             "claude-opus-5-5", "--verdict-json", json.dumps(verdict())])
    assert _json_of(calls[0][-1])["provider"] == "anthropic"
    calls.clear()
    ar.main(["comment", "--pr", "5", "--slug", "o/r", "--lane", "api", "--provider", "anthropic",
             "--verdict-json", json.dumps({**verdict(), "provider": "openai", "model": "gpt-6.2-astra"})])
    assert _json_of(calls[0][-1])["provider"] == "openai"


# --- the default OpenAI step: keyless tests, then one model_lanes call ------------------------------------------------
def _git(cwd, *a):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


@pytest.fixture
def wt(tmp_path):
    w = tmp_path / "wt"
    (w / "jr").mkdir(parents=True)
    (w / "jr" / "test_x.py").write_text(
        "import os\n\ndef test_no_credential():\n"
        "    assert not [k for k in os.environ if k in ('GH_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY')]\n")
    (w / "jr" / "x.py").write_text("X = 1\n")
    return w


class PrGh:
    def __call__(self, *args):
        if args[:2] == ("pr", "diff") and "--name-only" in args:
            return "jr/x.py\njr/test_x.py\napps/web/lib/a.test.ts\njr/test_gone.py\n"
        if args[:2] == ("pr", "diff"):
            return "diff --git a/jr/x.py b/jr/x.py\n+X = 1\n"
        if args[:2] == ("pr", "view"):
            return "## Why\nthe body [TEST]\n"
        if args[:2] == ("pr", "checks"):
            return "tests\tpass\n"
        raise AssertionError(args)


def test_the_default_openai_step_runs_the_touched_python_tests_keyless_then_calls_the_review_lane(wt, tmp_path):
    seen = {}

    def lanes_run(lane, prompt, workdir, *, env, context, providers, policy):
        seen.update(lane=lane, prompt=prompt, workdir=workdir, env=env, context=context, providers=providers,
                    policy=policy)
        return {"verdict": None, "provider": None, "model": None, "failures": [
            {"provider": "openai", "model": "m", "kind": "timeout", "detail": ""},
            {"provider": "anthropic", "model": "c", "kind": "not_configured", "detail": ""}]}

    step = ar.make_model_review(gh=PrGh(), slug="o/r", python=sys.executable, contract="THE CONTRACT",
                                env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GH_TOKEN": "ghp_x",
                                     "JR_OPENAI_BASE_URL": "http://127.0.0.1:1/v1"},
                                lanes_run=lanes_run, policy={"lanes": {"review": [{"provider": "openai"}, {"provider": "anthropic"}]}})
    out = step(5, HEAD, wt)
    assert seen["lane"] == "review" and seen["context"] == {"head": HEAD}
    for part in ("THE CONTRACT", "the body [TEST]", "+X = 1", "1 passed", "tests\tpass", HEAD):
        assert part in seen["prompt"], part
    assert "test_gone.py" not in seen["prompt"].split("## The keyless")[1].split("\n")[1]   # only files at head run
    assert set(seen["providers"]) == set()                     # the delegate is the caller's second step, not here
    assert [e["provider"] for e in seen["policy"]["lanes"]["review"]] == ["openai"]
    assert out["failures"] == [{"provider": "openai", "model": "m", "kind": "timeout", "detail": ""}]


def test_the_keyless_tests_import_the_heads_api_and_cli_never_an_installed_copy(tmp_path):
    """#2827's review, 2026-12-14: the runner's review interpreter held a copy of esp_atlas_api installed on
    2026-12-01 (no `tested` field), and the head's API tests failed against it with KeyError: 'tested'."""
    w = tmp_path / "wt"
    for pkg in ("api/src/esp_atlas_api", "cli/src/esp_atlas_cli"):
        (w / "apps" / pkg).mkdir(parents=True)
        (w / "apps" / pkg / "__init__.py").write_text("")
    (w / "apps" / "api" / "tests").mkdir()
    (w / "apps" / "api" / "tests" / "test_where.py").write_text(
        "import os, esp_atlas_api, esp_atlas_cli\n\ndef test_the_heads_packages():\n"
        "    for m in (esp_atlas_api, esp_atlas_cli):\n"
        "        assert os.path.realpath(m.__file__).startswith(os.path.realpath(os.getcwd())), m.__file__\n")
    out = ar.keyless_tests(sys.executable, w, ["apps/api/tests/test_where.py"], {"PATH": os.environ["PATH"]})
    assert "exit 0" in out and "1 passed" in out, out


def test_the_keyless_tests_import_the_prs_own_core_api_and_cli_code_and_no_credential(monkeypatch, tmp_path):
    """Every src dir of the PR's head is on PYTHONPATH, so its tests import the PR's own esp_atlas_api and esp_atlas_cli,
    never a copy installed in the reviewing interpreter (2026-12-14: an installed esp_atlas_api answered #2827's API
    test with the old model and the review read a FAIL the PR does not have)."""
    seen = {}

    def run(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return subprocess.CompletedProcess(cmd, 0, "1 passed\n", "")
    monkeypatch.setattr(ar.subprocess, "run", run)
    env = {"PATH": "/usr/bin", "HOME": str(tmp_path), "GH_TOKEN": "ghp_x", "OPENAI_API_KEY": "sk-x",
           "ANTHROPIC_API_KEY": "sk-ant-x", "PYTHONPATH": "/elsewhere"}
    out = ar.keyless_tests("python3", tmp_path, ["apps/api/tests/test_x.py"], env)
    assert seen["env"] == {"PATH": "/usr/bin", "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1",
                           "PYTHONPATH": "apps/core/src:apps/api/src:apps/cli/src:jr:scripts"}
    assert seen["cwd"] == tmp_path and "exit 0" in out and "1 passed" in out


def test_the_default_step_is_off_when_openai_is_not_first_in_the_policy(wt, tmp_path):
    step = ar.make_model_review(gh=PrGh(), slug="o/r", python=sys.executable, contract="C", env={},
                                lanes_run=lambda *a, **k: pytest.fail("called"),
                                policy={"lanes": {"review": [{"provider": "anthropic"}, {"provider": "openai"}]}})
    assert step(5, HEAD, wt) is None


# --- nothing from the OpenAI step may escape run_once (#2293's second BLOCK, 2026-11-30) ------------------------------
# A gh failure in the step (HTTP 406 on a diff over 20,000 lines, a transient error) used to raise out of run_once: no
# verdict, the delegate never ran, and the deterministic candidates() order crashed on the same PR every hour.
class DiffFails(FakeGh):
    def __init__(self, prs, fail_on):
        super().__init__(prs)
        self.fail_on = fail_on

    def __call__(self, *args):
        if args[:2] == ("pr", self.fail_on[1]) and (len(self.fail_on) < 3 or self.fail_on[2] in args):
            self.calls.append(args)
            raise RuntimeError(f"gh {' '.join(args[:3])}: HTTP 406: Sorry, the diff exceeded the maximum number of lines (20000)")
        return super().__call__(*args)


@pytest.mark.parametrize("fail_on", [("pr", "diff", "--name-only"), ("pr", "diff"), ("pr", "view")])
def test_a_gh_failure_in_the_openai_step_falls_through_to_the_delegate(fail_on, tmp_path):
    gh = DiffFails([pr(5)], fail_on)
    step = ar.make_model_review(gh=gh, slug="o/r", python=sys.executable, contract="C", env={},
                                lanes_run=lambda *a, **k: pytest.fail("the model must not be called"),
                                policy={"lanes": {"review": [{"provider": "openai"}, {"provider": "anthropic"}]}})
    fake_git.calls = []
    rep = ar.run_once(gh=gh, git=fake_git, delegate=delegate_answering({"verdict": "PASS"}, verdict("PASS")), slug="o/r",
                      now=NOW, state={}, prompt="REVIEW TASK", model_review=step)
    assert rep["outcome"] == "reviewed" and rep["provider"] == "anthropic"
    doc = _json_of(next(c for c in gh.writes() if c[:2] == ("pr", "comment"))[-1])
    assert doc["failures"] == [{"provider": "openai", "kind": "input_unreadable"}]


def test_an_unexpected_error_in_the_openai_step_is_recorded_and_the_delegate_reviews():
    gh = FakeGh([pr(5)])

    def broken(number, head, wt):
        raise KeyError("a bug in the OpenAI step")
    rep = run(gh, delegate_answering({"verdict": "PASS"}, verdict("PASS")), broken)
    assert rep["outcome"] == "reviewed" and rep["provider"] == "anthropic"
    doc = _json_of(next(c for c in gh.writes() if c[:2] == ("pr", "comment"))[-1])
    assert doc["failures"] == [{"provider": "openai", "kind": "provider_error"}]
