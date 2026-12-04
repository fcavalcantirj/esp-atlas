"""jr/uptime.py — the production probe that rolls a broken deploy back (SPEC-jr-self-heal.md §1g).

Every collaborator is a fake: `fetch(url, headers) -> HTTP status` (0 = transport error), `vercel(args, env) ->
(returncode, stdout)` and `post(text)`. No test reaches the network or the Vercel CLI."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import uptime

REPO = Path(__file__).resolve().parent.parent
T0 = datetime(2026, 12, 4, 19, 20, tzinfo=timezone.utc)
SITE = "https://esp-atlas.com"
ROUTES = ["/api/health", "/api/status", "/api/parts?limit=1"]
GOOD, BAD, NEWER = "dpl_good", "dpl_bad", "dpl_newer"
ENV = {"VERCEL_TOKEN": "t", "JR_VERCEL_SCOPE": "team", "JR_STATE_DIR": "unused"}


class World:
    """The site, the control endpoint and the Vercel CLI, as one fake."""

    def __init__(self, served=GOOD, site_ok=True, online=True, rollback_rc=0, deployments=(), build_ok=True):
        self.served, self.site_ok, self.online = served, site_ok, online
        self.rollback_rc, self.deployments, self.build_ok = rollback_rc, list(deployments), build_ok
        self.fetched, self.calls, self.raw, self.posts = [], [], [], []

    def fetch(self, url, headers=None):
        self.fetched.append((url, dict(headers or {})))
        if url.startswith("https://api.vercel.com"):
            return 404 if self.online else 0
        if not self.online:
            return 0
        if url.startswith(SITE):
            return 200 if self.site_ok else 500
        return 200 if (self.build_ok and (headers or {}).get("x-vercel-protection-bypass")) else 302

    def vercel(self, args, env):
        assert env.get("VERCEL_TOKEN"), "the CLI is never called without the token"
        assert args[-2:] == ["--scope", "team"], f"every CLI call names the team: {args}"
        self.raw.append(list(args))
        args = args[:-2]
        self.calls.append(list(args))
        if args[0] == "inspect":
            return 0, json.dumps({"id": self.served, "target": "production", "readyState": "READY"})
        if args[0] == "rollback":
            if self.rollback_rc == 0:
                self.served = args[1]
            return self.rollback_rc, ""
        if args[0] == "promote":
            self.served = args[1]
            return 0, ""
        if args[0] in ("ls", "list"):
            return 0, json.dumps({"deployments": self.deployments})
        raise AssertionError(f"unexpected vercel call {args}")

    def post(self, text):
        self.posts.append(text)


def _run(w, state, now, env=None):
    return uptime.run(now=now, state_path=state, env=ENV if env is None else env,
                      fetch=w.fetch, vercel=w.vercel, post=w.post)


def _state(state):
    return json.loads(Path(state).read_text())


@pytest.fixture
def state(tmp_path):
    return tmp_path / "uptime.json"


def _healthy_then_broken(w, state):
    """A healthy probe records GOOD, then a bad deploy is served and the API answers 500."""
    _run(w, state, T0)
    w.served, w.site_ok = BAD, False


def test_a_healthy_probe_records_the_serving_deployment_as_last_good(state):
    w = World()
    _run(w, state, T0)
    assert [u for u, _h in w.fetched if u.startswith(SITE)] == [SITE + r for r in ROUTES]
    s = _state(state)
    assert s["last_good"] == GOOD and s["fails"] == 0
    assert w.posts == [] and not [c for c in w.calls if c[0] == "rollback"]


def test_one_failed_probe_does_nothing_but_count(state):
    w = World()
    _healthy_then_broken(w, state)
    _run(w, state, T0 + timedelta(minutes=5))
    assert _state(state)["fails"] == 1
    assert w.posts == [] and not [c for c in w.calls if c[0] == "rollback"]


def test_the_second_consecutive_failure_rolls_back_once_to_the_last_good_and_posts(state):
    w = World()
    _healthy_then_broken(w, state)
    _run(w, state, T0 + timedelta(minutes=5))
    _run(w, state, T0 + timedelta(minutes=10))
    assert [c for c in w.calls if c[0] == "rollback"] == [["rollback", GOOD, "--yes", "--timeout", "3m"]]
    assert len(w.posts) == 1 and GOOD in w.posts[0] and BAD in w.posts[0] and "rolled back" in w.posts[0]
    assert "500" in w.posts[0] and "/api/health" in w.posts[0]
    s = _state(state)
    assert s["paused"] == GOOD and s["last_rollback_at"] == (T0 + timedelta(minutes=10)).isoformat()


def test_a_third_failure_of_the_same_incident_does_nothing_more(state):
    w = World(rollback_rc=1)
    _healthy_then_broken(w, state)
    for m in (5, 10, 15, 20):
        _run(w, state, T0 + timedelta(minutes=m))
    assert len([c for c in w.calls if c[0] == "rollback"]) == 1 and len(w.posts) == 1


def test_a_failed_rollback_is_posted_with_its_exit_code_and_starts_the_hour(state):
    w = World(rollback_rc=3)
    _healthy_then_broken(w, state)
    _run(w, state, T0 + timedelta(minutes=5))
    _run(w, state, T0 + timedelta(minutes=10))
    assert len(w.posts) == 1 and "rollback failed" in w.posts[0] and "exit 3" in w.posts[0]
    s = _state(state)
    assert s["last_rollback_at"] == (T0 + timedelta(minutes=10)).isoformat() and not s.get("paused")


def test_never_two_rollbacks_within_an_hour(state):
    w = World()
    _healthy_then_broken(w, state)
    _run(w, state, T0 + timedelta(minutes=5))
    _run(w, state, T0 + timedelta(minutes=10))                       # rollback 1, serving GOOD again
    w.site_ok = True
    _run(w, state, T0 + timedelta(minutes=15))                       # healthy: the incident is over
    w.served, w.site_ok = "dpl_bad2", False                          # a second bad deploy, 15 min after rollback 1
    _run(w, state, T0 + timedelta(minutes=25))
    _run(w, state, T0 + timedelta(minutes=30))
    assert len([c for c in w.calls if c[0] == "rollback"]) == 1
    assert "alert only" in w.posts[-1] and "60 minutes" in w.posts[-1]


def test_the_kill_switch_alerts_only(state):
    w = World()
    env = {**ENV, "JR_ROLLBACK": "0"}
    _run(w, state, T0, env)
    w.served, w.site_ok = BAD, False
    _run(w, state, T0 + timedelta(minutes=5), env)
    _run(w, state, T0 + timedelta(minutes=10), env)
    assert not [c for c in w.calls if c[0] in ("rollback", "promote")]
    assert len(w.posts) == 1 and "alert only" in w.posts[0] and "JR_ROLLBACK=0" in w.posts[0]


def test_without_a_token_the_cli_is_never_called_and_the_incident_is_an_alert(state):
    w = World()
    env = {"JR_STATE_DIR": "unused"}
    _run(w, state, T0, env)
    w.site_ok = False
    _run(w, state, T0 + timedelta(minutes=5), env)
    _run(w, state, T0 + timedelta(minutes=10), env)
    assert w.calls == []
    assert len(w.posts) == 1 and "alert only" in w.posts[0] and "VERCEL_TOKEN" in w.posts[0]


def test_when_the_last_good_deployment_is_still_serving_it_is_not_a_deploy_problem(state):
    w = World()
    _run(w, state, T0)
    w.site_ok = False                                                # same deployment, now failing
    _run(w, state, T0 + timedelta(minutes=5))
    _run(w, state, T0 + timedelta(minutes=10))
    assert not [c for c in w.calls if c[0] == "rollback"]
    assert len(w.posts) == 1 and "alert only" in w.posts[0] and "still serving" in w.posts[0]


def test_an_offline_runner_counts_nothing_and_acts_on_nothing(state):
    w = World()
    _healthy_then_broken(w, state)
    w.online = False
    for m in (5, 10, 15):
        _run(w, state, T0 + timedelta(minutes=m))
    assert _state(state)["fails"] == 0 and w.posts == [] and not [c for c in w.calls if c[0] == "rollback"]


def _rolled_back(w, state):
    _healthy_then_broken(w, state)
    _run(w, state, T0 + timedelta(minutes=5))
    _run(w, state, T0 + timedelta(minutes=10))
    w.site_ok = True
    _run(w, state, T0 + timedelta(minutes=15))                       # recovered (one post), nothing newer yet
    w.deployments = [{"id": NEWER, "state": "READY", "target": "production", "url": "newer.example.vercel.app",
                      "createdAt": int((T0 + timedelta(minutes=30)).timestamp() * 1000)},
                     {"id": BAD, "state": "READY", "target": "production", "url": "bad.example.vercel.app",
                      "createdAt": int((T0 - timedelta(minutes=10)).timestamp() * 1000)}]


def test_while_paused_a_newer_ready_build_that_passes_its_probe_is_promoted(state):
    w = World()
    _rolled_back(w, state)
    _run(w, state, T0 + timedelta(minutes=40), {**ENV, "VERCEL_AUTOMATION_BYPASS_SECRET": "b"})
    probed = [(u, h) for u, h in w.fetched if u.startswith("https://newer.example.vercel.app")]
    assert [u for u, _h in probed] == ["https://newer.example.vercel.app" + r for r in ROUTES]
    assert all(h.get("x-vercel-protection-bypass") == "b" for _u, h in probed)
    assert [c for c in w.calls if c[0] == "promote"] == [["promote", NEWER, "--yes", "--timeout", "3m"]]
    assert not _state(state).get("paused") and NEWER in w.posts[-1] and "promoted" in w.posts[-1]


def test_while_paused_without_the_bypass_secret_a_person_is_told_once_per_build(state):
    w = World()
    _rolled_back(w, state)
    n = len(w.posts)
    _run(w, state, T0 + timedelta(minutes=40))
    _run(w, state, T0 + timedelta(minutes=45))
    assert not [c for c in w.calls if c[0] == "promote"]
    assert len(w.posts) == n + 1 and f"vercel promote {NEWER}" in w.posts[-1]
    assert _state(state)["paused"] == GOOD


def test_while_paused_a_newer_build_that_fails_its_probe_is_not_promoted(state):
    w = World(build_ok=False)
    _rolled_back(w, state)
    _run(w, state, T0 + timedelta(minutes=40), {**ENV, "VERCEL_AUTOMATION_BYPASS_SECRET": "b"})
    assert not [c for c in w.calls if c[0] == "promote"]
    assert f"vercel promote {NEWER}" in w.posts[-1] and _state(state)["paused"] == GOOD


def test_the_runner_job_is_listed_every_five_minutes_with_its_secrets():
    jobs = {j["name"]: j for j in json.loads((REPO / "ops/runner/jobs.json").read_text())["jobs"]}
    job = jobs["uptime"]
    assert job["exec"].endswith("jr/uptime.py") and job["on_calendar"] == "*-*-* *:00/5:00 UTC"
    assert {"VERCEL_TOKEN", "VERCEL_AUTOMATION_BYPASS_SECRET", "TELEGRAM_BOT_TOKEN"} <= set(job["secrets"])
    assert "JR_ROLLBACK" in job["defaults_ok"]
    assert {"JR_VERCEL_SCOPE", "JR_LEDGER_ROOM", "JR_STATE_DIR"} <= set(job["settings"])


def test_every_cli_call_names_the_team_and_the_documented_flags(state):
    w = World()
    _rolled_back(w, state)
    _run(w, state, T0 + timedelta(minutes=40), {**ENV, "VERCEL_AUTOMATION_BYPASS_SECRET": "b"})
    assert ["inspect", "esp-atlas.com", "--json", "--scope", "team"] in w.raw
    assert ["rollback", GOOD, "--yes", "--timeout", "3m", "--scope", "team"] in w.raw
    assert ["ls", "esp-atlas", "--environment", "production", "--json", "--scope", "team"] in w.raw
    assert ["promote", NEWER, "--yes", "--timeout", "3m", "--scope", "team"] in w.raw


def test_without_a_scope_the_cli_is_never_called_and_the_incident_is_an_alert(state):
    w = World()
    env = {"VERCEL_TOKEN": "t", "JR_STATE_DIR": "unused"}
    _run(w, state, T0, env)
    w.site_ok = False
    _run(w, state, T0 + timedelta(minutes=5), env)
    _run(w, state, T0 + timedelta(minutes=10), env)
    assert w.raw == [] and len(w.posts) == 1 and "alert only" in w.posts[0] and "JR_VERCEL_SCOPE" in w.posts[0]


def test_one_recovery_line_follows_a_posted_incident_with_its_duration_and_the_serving_id(state):
    w = World()
    env = {**ENV, "JR_ROLLBACK": "0"}
    _run(w, state, T0, env)
    w.site_ok = False
    _run(w, state, T0 + timedelta(minutes=5), env)                    # first failed probe
    _run(w, state, T0 + timedelta(minutes=10), env)                   # incident posted
    w.site_ok = True
    _run(w, state, T0 + timedelta(minutes=15), env)
    _run(w, state, T0 + timedelta(minutes=20), env)
    assert len(w.posts) == 2 and "recovered" in w.posts[1] and "10 min" in w.posts[1] and GOOD in w.posts[1]


def test_a_single_failure_that_heals_posts_nothing(state):
    w = World()
    _run(w, state, T0)
    w.site_ok = False
    _run(w, state, T0 + timedelta(minutes=5))
    w.site_ok = True
    _run(w, state, T0 + timedelta(minutes=10))
    assert w.posts == []
