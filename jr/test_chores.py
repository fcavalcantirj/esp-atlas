"""Jr's chores (jr/chores.py, SPEC-jr-self-heal.md §1d, 2026-11-18): the routine work a person did on open PRs.

Owner, Nov 18: "make jr automatically do chores. site must be self sufficient." Measured that night: 31 open
PRs, 8 conflicting with main and resolved by hand, every agent BLOCK waiting for a person. Each hourly tick
now (a) records a `conflict:#n` incident for a code PR that conflicts with main, (b) records a
`review-fix:#n` incident for a PR whose agent review is BLOCK at its current head, with the findings as
evidence, (c) resolves those incidents when the PR is fixed, merged or closed, and (d) once a UTC day tells
the owner what still needs a human. Incidents reach the delegate only through `claim --pr-fix` and the
`pr_fix_dispatch` switch. Deterministic, fake gh only.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from types import SimpleNamespace

import agent_review as ar
import chores
import ci_watch as cw

@pytest.fixture(autouse=True)
def _the_expiry_never_reaches_git_or_the_network(monkeypatch):
    """chores.run() ends with expire_tick_prs, whose defaults fetch a branch and read live upstreams. No test
    may do that by accident: a test that means to exercise it stubs both itself."""
    def not_stubbed(*a, **k):
        raise RuntimeError("this test did not stub the tick-PR expiry")
    monkeypatch.setattr(chores, "_fetch_branch", not_stubbed)
    monkeypatch.setattr(chores, "_guard", not_stubbed)


def trend_row(date, firmware=170, recipes=348, with_fw=62, zero_fw=59, usb=66):
    return {"date": date, "firmware_count": firmware, "recipe_count": recipes, "boards_with_firmware": with_fw,
            "boards_zero_firmware": zero_fw, "board_fields": {"usb_serial": {"count": usb, "pct": 54.5}}}


def write_trend(path, rows):
    import json as _json
    path.write_text("".join(_json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def _a_growing_catalog_unless_a_test_says_otherwise(monkeypatch, tmp_path):
    """The daily line reads the catalog's growth from docs/telemetry/data-trend.jsonl. Every test gets a trend
    that grew by one firmware each day of November, so only the tests about growth see anything else."""
    rows = [trend_row(f"2026-11-{d:02d}", firmware=150 + d) for d in range(1, 31)]
    monkeypatch.setattr(chores, "TREND", write_trend(tmp_path / "data-trend.jsonl", rows))


NOW = "2026-11-19T12:05:00+00:00"
LATER = "2026-11-19T13:05:00+00:00"
H1, H2 = "1" * 40, "2" * 40


def pr(n, state="CLEAN", branch="feat/x", head=H1, labels=(), draft=False, base="main", fork=False,
       updated="2026-11-19T10:00:00Z", created="2026-11-19T09:00:00Z"):
    return {"number": n, "headRefName": branch, "headRefOid": head, "mergeStateStatus": state, "isDraft": draft,
            "labels": [{"name": l} for l in labels], "baseRefName": base, "isCrossRepository": fork,
            "updatedAt": updated, "createdAt": created}


def block(head=H1, findings=("jr/x.py:3 the loop never ends",)):
    v = {"verdict": "BLOCK", "head": head, "findings": list(findings), "checked": ["pytest"]}
    return {"user": {"login": "espatlas-jr"}, "body": ar.render_comment(v, "subscription")}


class Gh:
    def __init__(self, prs, comments=None, states=None, merged=()):
        self.prs, self.comments, self.states, self.calls = prs, comments or {}, states or {}, []
        self.merged = list(merged) if merged is not None else None          # None: the merged list fails

    def __call__(self, *a):
        self.calls.append(a)
        if a[:2] == ("pr", "list") and "merged" in a:
            if self.merged is None:
                return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
            return SimpleNamespace(returncode=0, stdout=json.dumps(self.merged), stderr="")
        if a[:2] == ("pr", "list"):
            return SimpleNamespace(returncode=0, stdout=json.dumps(self.prs), stderr="")
        if a[:2] == ("pr", "view"):
            return SimpleNamespace(returncode=0, stdout=json.dumps({"state": self.states.get(int(a[2]), "OPEN")}), stderr="")
        if a[:1] == ("api",) and "/issues/" in a[1]:
            n = int(a[1].split("/issues/")[1].split("/")[0])
            return SimpleNamespace(returncode=0, stdout=json.dumps(self.comments.get(n, [])), stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="unexpected")


def _store(tmp_path):
    return cw.Store(tmp_path / "incidents.json")


def _incidents(store):
    return {r["context"]["check"]: r for r in store._load()["incidents"].values()}


def test_a_code_pr_conflicting_with_main_is_a_conflict_incident_with_its_branch_and_head(tmp_path):
    store = _store(tmp_path)
    out = chores.run(Gh([pr(7, "DIRTY", branch="feat/y", head=H1), pr(8)]), store, NOW, slug="o/r")
    rec = _incidents(store)["conflict:#7"]
    ev = rec["context"]["evidence"]
    assert ev["pr"] == 7 and ev["pr_branch"] == "feat/y" and ev["pr_head"] == H1 and rec["state"] == "open"
    assert out["recorded"] == [rec["id"]] and len(_incidents(store)) == 1


def test_tick_research_drafts_forks_and_stacked_prs_are_never_chores(tmp_path):
    store = _store(tmp_path)
    prs = [pr(1, "DIRTY", branch="jr/tick-20261118-0700"), pr(2, "DIRTY", branch="jr/research-pam-1"),
           pr(3, "DIRTY", draft=True), pr(4, "DIRTY", fork=True), pr(5, "DIRTY", base="feat/base")]
    chores.run(Gh(prs), store, NOW, slug="o/r")
    assert _incidents(store) == {}


def test_a_heal_pr_in_conflict_is_a_chore(tmp_path):
    store = _store(tmp_path)
    chores.run(Gh([pr(9, "DIRTY", branch="jr/heal-abc123def456")]), store, NOW, slug="o/r")
    assert "conflict:#9" in _incidents(store)


def test_a_block_verdict_at_the_current_head_is_a_review_fix_incident_with_the_findings(tmp_path):
    store = _store(tmp_path)
    gh = Gh([pr(11, labels=["needs-human"], head=H1)], comments={11: [block(H1)]})
    chores.run(gh, store, NOW, slug="o/r")
    ev = _incidents(store)["review-fix:#11"]["context"]["evidence"]
    assert ev["findings"] == ["jr/x.py:3 the loop never ends"] and ev["pr_head"] == H1


def test_a_block_for_an_older_head_is_not_a_review_fix(tmp_path):
    store = _store(tmp_path)
    gh = Gh([pr(11, labels=["needs-human"], head=H2)], comments={11: [block(H1)]})
    chores.run(gh, store, NOW, slug="o/r")
    assert _incidents(store) == {}


def test_comments_are_read_only_for_prs_labelled_needs_human(tmp_path):
    gh = Gh([pr(1), pr(2, "DIRTY"), pr(3, labels=["needs-human"])])
    chores.run(gh, _store(tmp_path), NOW, slug="o/r")
    assert [c[1] for c in gh.calls if c[:1] == ("api",)] == ["repos/o/r/issues/3/comments"]


def test_a_fixed_pr_resolves_its_incident(tmp_path):
    store = _store(tmp_path)
    chores.run(Gh([pr(7, "DIRTY")]), store, NOW, slug="o/r")
    chores.run(Gh([pr(7, "CLEAN", head=H2)]), store, LATER, slug="o/r")
    assert _incidents(store)["conflict:#7"]["state"] == "open"                 # one absent pass may be a blink
    out = chores.run(Gh([pr(7, "CLEAN", head=H2)]), store, "2026-11-19T14:05:00+00:00", slug="o/r")
    assert _incidents(store)["conflict:#7"]["state"] == "resolved" and len(out["resolved"]) == 1


def test_pr_fix_dispatches_never_move_the_human_ack_brake(tmp_path):
    # 5th review of #1857: every "credit" rule for a PR fix could be gamed; PR fixes are bounded on their own
    store = _store(tmp_path)
    chores.run(Gh([pr(n, "DIRTY") for n in (7, 8, 9)]), store, NOW, slug="o/r")
    for _ in range(3):
        assert store.claim(NOW, allow_pr_fix=True)
    assert int(store._load().get("auto_since_ack") or 0) == 0 and not store._load().get("halted")
    chores.run(Gh([], states={7: "MERGED", 8: "CLOSED", 9: "MERGED"}), store, LATER, slug="o/r")
    assert int(store._load().get("auto_since_ack") or 0) == 0
    assert {r["state"] for r in _incidents(store).values()} == {"resolved"}

def test_a_dispatched_fix_that_pushed_a_new_head_is_marked_pushed(tmp_path):
    store = _store(tmp_path)
    chores.run(Gh([pr(7, "DIRTY", head=H1)]), store, NOW, slug="o/r")
    store.claim(NOW, allow_pr_fix=True)
    chores.run(Gh([pr(7, "DIRTY", head=H2)]), store, LATER, slug="o/r")
    rec = _incidents(store)["conflict:#7"]
    assert rec["state"] == "pushed" and rec["pushed_head"] == H2


def merged(*logins):
    return [{"number": 100 + i, "headRefName": "x", "mergedBy": {"login": l}} for i, l in enumerate(logins)]


def merged_jr(*logins, branch="jr/tick-20261119-0100"):
    return [{"number": 200 + i, "headRefName": branch, "mergedBy": {"login": l}} for i, l in enumerate(logins)]


def test_the_daily_line_comes_once_a_utc_day_from_12z_with_the_numbers(tmp_path):
    store = _store(tmp_path)
    prs = [pr(3, branch="jr/tick-20261118-0700", labels=["needs-human"], updated="2026-11-18T12:00:00Z")]
    gh = Gh(prs, merged=merged_jr("espatlas-jr", "espatlas-jr", "fcavalcantirj"))
    early = chores.run(gh, store, "2026-11-19T11:05:00+00:00", slug="o/r")
    first = chores.run(gh, store, NOW, slug="o/r")
    again = chores.run(gh, store, LATER, slug="o/r")
    assert early["digest"] is None and again["digest"] is None
    line = first["digest"]
    assert line.startswith("🧹 Jr daily 2026-11-19") and "merged by Jr 2" in line and "Jr's PRs merged by a person 1" in line
    assert "#3 needs-human 24 h" in line and "self-sufficient 0/7 days" in line


def _day(store, gh, day):
    return chores.run(gh, store, f"2026-11-{day}T12:05:00+00:00", slug="o/r")["digest"]


def test_self_sufficient_days_count_up_and_a_human_merge_breaks_the_run(tmp_path):
    store = _store(tmp_path)
    clean = Gh([], merged=merged("espatlas-jr", "github-actions[bot]"))
    assert "self-sufficient 1/7 days" in _day(store, clean, 19)
    assert "self-sufficient 2/7 days" in _day(store, clean, 20)
    assert "self-sufficient 0/7 days" in _day(store, Gh([], merged=merged_jr("fcavalcantirj")), 21)   # a person merged JR'S PR
    assert "self-sufficient 1/7 days" in _day(store, clean, 22)


def test_a_waiting_needs_human_pr_or_a_halted_heal_is_not_a_self_sufficient_day(tmp_path):
    store = _store(tmp_path)
    assert "self-sufficient 0/7 days" in _day(store, Gh([pr(3, branch="jr/heal-abc", labels=["needs-human"])], merged=[]), 19)
    data = store._load()
    data["halted"] = True
    store._save(data)
    assert "self-sufficient 0/7 days" in _day(store, Gh([pr(1)], merged=[]), 20)


def test_unreadable_merges_never_count_as_a_self_sufficient_day(tmp_path):
    line = _day(_store(tmp_path), Gh([pr(1)], merged=None), 19)
    assert "merges unreadable" in line and "self-sufficient 0/7 days" in line


def test_seven_days_say_so(tmp_path):
    store = _store(tmp_path)
    clean = Gh([], merged=merged("espatlas-jr"))
    lines = [_day(store, clean, d) for d in range(19, 26)]
    assert "self-sufficient 7/7 days" in lines[-1] and "SELF-SUFFICIENT" in lines[-1]
    assert "SELF-SUFFICIENT" not in lines[-2]


def test_a_dry_run_writes_nothing(tmp_path):
    out = chores.run(Gh([pr(7, "DIRTY")]), _store(tmp_path), NOW, slug="o/r", dry_run=True)
    assert out["would"] == ["record conflict:#7"] and not (tmp_path / "incidents.json").exists()


def test_github_unreadable_is_unavailable_never_raises(tmp_path):
    def broken(*a):
        return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
    assert chores.run(broken, _store(tmp_path), NOW, slug="o/r")["status"] == "unavailable"


# --- the claim gate --------------------------------------------------------------------------------------

def _two_kinds(tmp_path):
    store = _store(tmp_path)
    store.record(cw.Verdict(kind="incident", source="main", check="tests", fingerprint="c" * 64), "2026-11-19T01:00:00+00:00")
    chores.run(Gh([pr(7, "DIRTY")]), store, NOW, slug="o/r")
    return store


def test_without_the_pr_fix_flag_claim_never_hands_out_a_pr_fix(tmp_path):
    store = _two_kinds(tmp_path)
    assert store.claim(NOW)["context"]["check"] == "tests"
    assert store.claim(LATER) is None


def test_with_the_flag_pr_fixes_have_their_own_daily_budget(tmp_path):
    store = _store(tmp_path)
    chores.run(Gh([pr(n, "DIRTY") for n in range(1, 7)]), store, NOW, slug="o/r")
    got = [store.claim(NOW, allow_pr_fix=True) for _ in range(6)]
    data = store._load()
    data["auto_since_ack"] = 0
    assert sum(1 for g in got if g) == cw.PR_FIX_DAILY                 # own budget; the ack brake is not theirs


def test_pr_fix_dispatch_needs_the_reviewed_flag_and_no_kill_variable(tmp_path):
    p = tmp_path / "autonomy.json"
    p.write_text(json.dumps({"pr_fix_dispatch": True}))
    assert cw.pr_fix_dispatch_allowed(p, {}) is True
    assert cw.pr_fix_dispatch_allowed(p, {"JR_PR_FIX_DISPATCH": "0"}) is False
    p.write_text(json.dumps({"pr_fix_dispatch": False}))
    assert cw.pr_fix_dispatch_allowed(p, {}) is False
    assert cw.pr_fix_dispatch_allowed(tmp_path / "missing.json", {}) is False


def test_heal_and_resolver_prs_are_reviewed_by_the_agent_too():
    assert "heal" not in ar.SKIP_KINDS and "resolver" not in ar.SKIP_KINDS


# --- the hourly tick runs the chores ---------------------------------------------------------------------

def test_the_tick_runs_the_chores_and_sends_their_nudges_and_digest(tmp_path):
    import tick
    from test_tick import git_ok, gh_ok, run
    seen, sent = [], []

    def chores_runner(gh, now, dry_run):
        seen.append(dry_run)
        return {"status": "ok", "recorded": ["abc"], "resolved": [], "nudges": ["🔧 nudge"], "digest": "🧹 Jr chores x"}
    r = run(git=git_ok(tmp_path), gh=gh_ok(rate="120"), chores_runner=chores_runner, notifier=sent.append)
    assert r.aborted and seen == [False] and r.chores["recorded"] == ["abc"]       # runs after an abort too
    assert "🔧 nudge" in sent and "🧹 Jr chores x" in sent


def test_a_broken_chores_runner_never_changes_the_tick(tmp_path):
    from test_tick import git_ok, gh_ok, run

    def boom(gh, now, dry_run):
        raise RuntimeError("x")
    r = run(git=git_ok(tmp_path), gh=gh_ok(rate="120"), chores_runner=boom)
    assert r.aborted == "GitHub rate limit low: 120 < 500" and r.chores["status"] == "unavailable"


def test_the_hourly_main_wires_the_default_chores_runner():
    import inspect
    import tick
    assert "chores_runner=default_chores_runner" in inspect.getsource(tick.main)


def test_the_switch_file_ships_pr_fix_dispatch_on_by_reviewed_pr():
    from pathlib import Path
    doc = json.loads((Path(__file__).resolve().parent / "autonomy.json").read_text())
    assert doc["pr_fix_dispatch"] is True


def test_a_merged_ci_heal_pr_resets_the_ack_brake_too(tmp_path):
    store = _store(tmp_path)
    store.record(cw.Verdict(kind="incident", source="main", check="tests", fingerprint="c" * 64), NOW)
    rec = store.claim(NOW)
    store.progress({rec["branch"]: 42}, NOW)
    data = store._load()
    data["auto_since_ack"] = 3
    data["halted"] = True
    store._save(data)
    store.progress({rec["branch"]: 42}, LATER, merged={41})
    assert store._load()["auto_since_ack"] == 3
    store.progress({rec["branch"]: 42}, LATER, merged={42})
    assert store._load()["auto_since_ack"] == 0 and store._load()["halted"] is False


def test_a_pr_open_a_day_without_any_label_still_waits_on_someone(tmp_path):
    T = "jr/tick-20261117-1200"
    prs = [pr(5, branch=T, created="2026-11-17T12:00:00Z"), pr(6, branch=T, created="2026-11-18T06:00:00Z", updated=NOW),
           pr(7, branch=T), pr(8, branch=T, draft=True, created="2026-11-01T00:00:00Z")]
    line = chores.run(Gh(prs, merged=merged("espatlas-jr")), _store(tmp_path), NOW, slug="o/r")["digest"]
    # Jr's own open PRs are its queue (shown with the oldest's age from createdAt: CI touching #6 changes nothing)
    assert "Jr's own queue: 3 open (oldest #5, 48 h)" in line and "self-sufficient 1/7 days" in line


# --- a red required check on ANY open PR is work, not silence (2026-11-19: tick PR #1828 sat red on `tests`;
#     ci_watch only declares a tick break when the two NEWEST tick PRs fail alike) ---------------------------

LOG = ("2026-11-18T14:29:28Z FAILED apps/core/tests/test_firmware.py::test_recipes_for_firmware_m5_crystal_is_no_longer_orphaned"
       " - AssertionError: assert {'m5cardputer__m5-crystal'} == {'m5stick-cplus2__m5-crystal'}\n"
       "2026-11-18T14:29:28Z E       AssertionError: assert {'m5cardputer__m5-crystal'} == {'m5stick-cplus2__m5-crystal'}\n")


def red(name="tests", run=111, job=222, conclusion="FAILURE"):
    return {"name": name, "conclusion": conclusion, "detailsUrl": f"https://github.com/o/r/actions/runs/{run}/job/{job}"}


class RedGh(Gh):
    def __init__(self, prs, required=("schema", "tests", "jr-tests"), behind=0, **kw):
        super().__init__(prs, **kw)
        self.required, self.behind = list(required), behind

    def __call__(self, *a):
        if a[:1] == ("api",) and "/compare/" in a[1]:
            self.calls.append(a)
            return SimpleNamespace(returncode=0, stdout=json.dumps({"ahead_by": self.behind}), stderr="")
        if a[:2] == ("api", "repos/o/r/branches/main"):
            self.calls.append(a)
            return SimpleNamespace(returncode=0, stdout=json.dumps(
                {"protection": {"required_status_checks": {"contexts": self.required}}}), stderr="")
        if a[:1] == ("api",) and "/actions/jobs/" in a[1]:
            self.calls.append(a)
            return SimpleNamespace(returncode=0, stdout=LOG, stderr="")
        if a[:2] == ("run", "rerun") or (a[:3] == ("api", "-X", "PUT") and a[3].endswith("/update-branch")):
            self.calls.append(a)
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return super().__call__(*a)


def tick_pr(n, checks, head=H1, labels=("jr-review",)):
    p = pr(n, branch=f"jr/tick-20261118-07{n % 100:02d}", head=head, labels=labels)
    p["statusCheckRollup"] = checks
    return p


def test_a_red_required_check_is_rerun_once_first(tmp_path):
    store, gh = _store(tmp_path), RedGh([tick_pr(28, [red()])])
    out = chores.run(gh, store, NOW, slug="o/r")
    assert ("run", "rerun", "111", "--failed") in gh.calls and out["reruns"] == [28]
    assert _incidents(store) == {}
    chores.run(gh, store, LATER, slug="o/r")
    assert [c for c in gh.calls if c[:2] == ("run", "rerun")] == [("run", "rerun", "111", "--failed")]   # once per head


def test_a_content_pr_still_red_after_the_rerun_is_a_heal_incident_on_main_keyed_by_the_failing_test(tmp_path):
    store = _store(tmp_path)
    chores.run(RedGh([tick_pr(28, [red()])]), store, NOW, slug="o/r")
    chores.run(RedGh([tick_pr(28, [red()]), tick_pr(35, [red(run=333, job=444)], head=H2)]), store, LATER, slug="o/r")
    recs = [r for r in store._load()["incidents"].values() if r["context"]["check"].startswith("pr-red:")]
    assert len(recs) == 1, recs                                  # one broken test across PRs = one break
    c = recs[0]["context"]
    assert c["failed"].endswith("test_recipes_for_firmware_m5_crystal_is_no_longer_orphaned") and "AssertionError" in (c["assertion"] or "")
    assert c["evidence"]["prs"] == [28] and c["evidence"]["check"] == "tests"
    assert not cw.is_pr_fix(recs[0]) and recs[0]["branch"].startswith("jr/heal-")   # the CI launcher claims it


def test_a_code_pr_still_red_after_the_rerun_is_fixed_in_place(tmp_path):
    p = pr(40, branch="feat/z")
    p["statusCheckRollup"] = [red("jr-tests")]
    store = _store(tmp_path)
    chores.run(RedGh([p]), store, NOW, slug="o/r")
    chores.run(RedGh([p]), store, LATER, slug="o/r")
    rec = _incidents(store)["ci-fix:#40"]
    assert cw.is_pr_fix(rec) and rec["context"]["evidence"]["check"] == "jr-tests"


def test_a_non_required_or_infra_red_is_never_a_chore(tmp_path):
    store, gh = _store(tmp_path), RedGh([tick_pr(28, [red("sources-live"), red("tests", conclusion="CANCELLED")])])
    chores.run(gh, store, NOW, slug="o/r")
    chores.run(gh, store, LATER, slug="o/r")
    assert _incidents(store) == {} and not [c for c in gh.calls if c[:2] == ("run", "rerun")]


def test_a_red_pr_behind_main_gets_main_merged_in_once_before_it_becomes_a_job(tmp_path):
    store = _store(tmp_path)
    chores.run(RedGh([tick_pr(28, [red()])], behind=3), store, NOW, slug="o/r")            # rerun first
    gh = RedGh([tick_pr(28, [red()])], behind=3)
    chores.run(gh, store, LATER, slug="o/r")
    chores.run(gh, store, "2026-11-19T14:05:00+00:00", slug="o/r")
    assert [c for c in gh.calls if c[:3] == ("api", "-X", "PUT")] == [
        ("api", "-X", "PUT", "repos/o/r/pulls/28/update-branch", "-f", f"expected_head_sha={H1}")]   # once per head
    assert [r for r in _incidents(store) if r.startswith("pr-red:")]          # still red, updated: now a job


def test_a_red_content_pr_resolves_its_incident_when_it_turns_green(tmp_path):
    store = _store(tmp_path)
    chores.run(RedGh([tick_pr(28, [red()])]), store, NOW, slug="o/r")
    chores.run(RedGh([tick_pr(28, [red()])]), store, LATER, slug="o/r")
    rec = next(r for r in store._load()["incidents"].values() if r["context"]["check"].startswith("pr-red:"))
    green = RedGh([tick_pr(28, [{"name": "tests", "conclusion": "SUCCESS", "detailsUrl": ""}], head=H2)])
    chores.run(green, store, "2026-11-19T16:05:00+00:00", slug="o/r")
    assert store.get(rec["id"])["state"] == "open"                         # one green pass may be a blink
    chores.run(green, store, "2026-11-19T17:05:00+00:00", slug="o/r")
    assert store.get(rec["id"])["state"] == "resolved"


def test_an_unreadable_compare_never_merges_main_into_a_pr(tmp_path):
    class NoCompare(RedGh):
        def __call__(self, *a):
            if a[:1] == ("api",) and "/compare/" in a[1]:
                return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
            return super().__call__(*a)
    store = _store(tmp_path)
    gh = NoCompare([tick_pr(28, [red()])])
    chores.run(gh, store, NOW, slug="o/r")
    chores.run(gh, store, LATER, slug="o/r")
    assert not [c for c in gh.calls if c[:3] == ("api", "-X", "PUT")]


def test_drafts_and_forks_are_never_rerun(tmp_path):
    a, b = pr(50, draft=True), pr(51, fork=True)
    a["statusCheckRollup"] = b["statusCheckRollup"] = [red()]
    gh = RedGh([a, b])
    chores.run(gh, _store(tmp_path), NOW, slug="o/r")
    assert not [c for c in gh.calls if c[:2] == ("run", "rerun")]



# --- review BLOCK of #1857 (2026-11-19) ------------------------------------------------------------------

def test_rerun_and_merge_main_happen_once_per_failure_not_per_head_so_a_red_pr_becomes_a_job(tmp_path):
    # main moves every hour: each update-branch makes a new head; per-head memory looped forever (0 incidents)
    store = _store(tmp_path)
    heads = ["%040x" % i for i in range(1, 12)]
    for hour, head in enumerate(heads):
        chores.run(RedGh([tick_pr(28, [red()], head=head)], behind=1), store, f"2026-11-19T{hour:02d}:05:00+00:00", slug="o/r")
    data = store._load()
    assert [r for r in data["incidents"].values() if r["context"]["check"].startswith("pr-red:")]
    assert len(data.get("reruns") or {}) == 1 and len(data.get("updated_branch") or {}) == 1


def test_a_person_merging_a_pr_whose_chore_was_never_dispatched_does_not_lift_the_brake(tmp_path):
    store = _store(tmp_path)
    chores.run(Gh([pr(50, "DIRTY")]), store, NOW, slug="o/r")              # recorded, switch off: never dispatched
    data = store._load()
    data.update(auto_since_ack=3, halted=True)
    store._save(data)
    chores.run(Gh([], states={50: "MERGED"}), store, LATER, slug="o/r")
    assert store._load()["auto_since_ack"] == 3 and store._load()["halted"] is True



def test_a_failure_whose_assertion_text_changes_every_run_still_becomes_a_job(tmp_path):
    # 2nd review of #1857: a tmp path in the assertion made a new key every hour -> 24 reruns, 0 incidents
    store = _store(tmp_path)

    class Varying(RedGh):
        n = 0

        def __call__(self, *a):
            if a[:1] == ("api",) and "/actions/jobs/" in a[1]:
                Varying.n += 1
                self.calls.append(a)
                log = LOG.replace("{'m5cardputer__m5-crystal'}", "{'/tmp/pytest-%s/x'}" % ("abcdefgh"[Varying.n % 8] * 6))
                return SimpleNamespace(returncode=0, stdout=log, stderr="")
            return super().__call__(*a)
    for hour in range(6):
        gh = Varying([tick_pr(28, [red()], head="%040x" % (hour + 1))], behind=1)
        chores.run(gh, store, f"2026-11-19T{hour:02d}:05:00+00:00", slug="o/r")
    data = store._load()
    assert len(data["reruns"]) == 1 and len(data["updated_branch"]) == 1
    assert [r for r in data["incidents"].values() if r["context"]["check"].startswith("pr-red:")]



# --- 3rd review of #1857 (2026-11-19): blinks, and the pushed -> productive path ---------------------------

def test_a_dispatched_fix_is_never_resolved_by_a_blink_and_a_pushed_fix_resolves_after_two_clean_passes(tmp_path):
    store = _store(tmp_path)
    chores.run(Gh([pr(7, "DIRTY", head=H1)]), store, NOW, slug="o/r")
    store.claim(NOW, allow_pr_fix=True)
    for t in ("13", "14"):                                                    # blinks while the fix is in flight
        chores.run(Gh([pr(7, "UNKNOWN", head=H1)]), store, f"2026-11-19T{t}:05:00+00:00", slug="o/r")
    assert _incidents(store)["conflict:#7"]["state"] == "dispatched"
    chores.run(Gh([pr(7, "CLEAN", head=H2)]), store, "2026-11-19T15:05:00+00:00", slug="o/r")   # our push
    assert _incidents(store)["conflict:#7"]["state"] == "pushed"
    chores.run(Gh([pr(7, "CLEAN", head=H2)]), store, "2026-11-19T16:05:00+00:00", slug="o/r")
    assert _incidents(store)["conflict:#7"]["state"] == "resolved"


def test_a_one_pass_blink_never_records_a_second_incident(tmp_path):
    store = _store(tmp_path)
    for t, state in (("12", "DIRTY"), ("13", "UNKNOWN"), ("14", "DIRTY")):
        chores.run(Gh([pr(7, state)]), store, f"2026-11-19T{t}:05:00+00:00", slug="o/r")
    assert len(store._load()["incidents"]) == 1 and _incidents(store)["conflict:#7"]["state"] == "open"



# --- 4th review of #1857 (2026-11-19) -------------------------------------------------------------------

def test_a_pr_red_heal_in_flight_is_never_resolved_by_one_pending_pass(tmp_path):
    store = _store(tmp_path)
    chores.run(RedGh([tick_pr(28, [red()])]), store, NOW, slug="o/r")
    chores.run(RedGh([tick_pr(28, [red()])]), store, LATER, slug="o/r")
    rec = store.claim(LATER)
    assert rec and rec["context"]["check"].startswith("pr-red:")
    pending = {"name": "tests", "conclusion": None, "status": "IN_PROGRESS", "detailsUrl": ""}
    chores.run(RedGh([tick_pr(28, [pending])]), store, "2026-11-19T14:05:00+00:00", slug="o/r")
    chores.run(RedGh([tick_pr(28, [red()])]), store, "2026-11-19T15:05:00+00:00", slug="o/r")
    assert store.get(rec["id"])["state"] == "dispatched"
    assert len([r for r in store._load()["incidents"] if r.startswith(rec["id"])]) == 1   # no -2


def test_an_unjudged_push_lifts_no_brake(tmp_path):
    store = _store(tmp_path)
    gh = Gh([pr(11, labels=["needs-human"], head=H1)], comments={11: [block(H1)]})
    chores.run(gh, store, NOW, slug="o/r")
    store.claim(NOW, allow_pr_fix=True)
    data = store._load()
    data.update(auto_since_ack=3, halted=True)
    store._save(data)
    unjudged = Gh([pr(11, labels=["needs-human"], head=H2)], comments={11: [block(H1)]})
    for t in ("13", "14", "15"):
        chores.run(unjudged, store, f"2026-11-19T{t}:05:00+00:00", slug="o/r")
    assert store._load()["auto_since_ack"] == 3 and store._load()["halted"] is True


def test_a_pushed_fix_that_stays_broken_stalls_for_a_human(tmp_path):
    store = _store(tmp_path)
    chores.run(Gh([pr(7, "DIRTY", head=H1)]), store, NOW, slug="o/r")
    store.claim(NOW, allow_pr_fix=True)
    chores.run(Gh([pr(7, "DIRTY", head=H2)]), store, LATER, slug="o/r")
    assert _incidents(store)["conflict:#7"]["state"] == "pushed"
    chores.run(Gh([pr(7, "DIRTY", head=H2)]), store, "2026-11-19T19:05:00+00:00", slug="o/r")
    assert _incidents(store)["conflict:#7"]["state"] == "stalled"



def test_chores_never_merge_main_into_a_pr_whose_fix_is_in_flight(tmp_path):
    p = pr(40, branch="feat/z")
    p["statusCheckRollup"] = [red("jr-tests")]
    store = _store(tmp_path)
    chores.run(Gh([pr(40, "DIRTY", branch="feat/z")]), store, NOW, slug="o/r")
    store.claim(NOW, allow_pr_fix=True)                                      # conflict:#40 is with the delegate
    gh = RedGh([p], behind=2)
    chores.run(gh, store, LATER, slug="o/r")
    chores.run(gh, store, "2026-11-19T14:05:00+00:00", slug="o/r")
    assert not [c for c in gh.calls if c[:3] == ("api", "-X", "PUT")]



# --- 6th review of #1857 (2026-11-19): one fix at a time per PR, from its live head ------------------------

def test_two_fixes_are_never_out_on_the_same_pr_at_once(tmp_path):
    store = _store(tmp_path)
    gh = Gh([pr(7, "DIRTY", labels=["needs-human"], head=H1)], comments={7: [block(H1)]})
    chores.run(gh, store, NOW, slug="o/r")
    assert {"conflict:#7", "review-fix:#7"} <= set(_incidents(store))
    first = store.claim(NOW, allow_pr_fix=True)
    assert first and store.claim(NOW, allow_pr_fix=True) is None              # the other waits for this one


def test_an_open_fix_follows_the_prs_live_head_before_it_is_handed_out(tmp_path):
    store = _store(tmp_path)
    chores.run(Gh([pr(7, "DIRTY", head=H1)]), store, NOW, slug="o/r")
    chores.run(Gh([pr(7, "DIRTY", head=H2)]), store, LATER, slug="o/r")       # a person pushed; still conflicting
    rec = store.claim(LATER, allow_pr_fix=True)
    assert rec["context"]["evidence"]["pr_head"] == H2


# --- 2026-11-19: GitHub computes mergeability lazily -----------------------------------------------------------
# Measured: one listing right after main moved read 17 of 25 PRs as UNKNOWN; 12 s later 6 were CONFLICTING. The
# tick lists once an hour, so conflicts were (almost) never seen: #1835/#1836 stayed conflicting for 14 h although
# review_refresh's dry run said would_refresh. A listing with UNKNOWN in it is read again, a few times.

@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(chores, "SLEEP", slept.append)
    return slept


class Lazy(Gh):
    """The first `after` listings answer UNKNOWN for every PR, then the real state."""
    def __init__(self, prs, after=1, **kw):
        super().__init__(prs, **kw)
        self.after, self.lists = after, 0

    def __call__(self, *a):
        if a[:2] == ("pr", "list") and "merged" not in a:
            self.lists += 1
            if self.lists <= self.after:
                self.calls.append(a)
                return SimpleNamespace(returncode=0, stdout=json.dumps([{**p, "mergeStateStatus": "UNKNOWN"} for p in self.prs]), stderr="")
        return super().__call__(*a)


def test_a_listing_that_reads_unknown_is_read_again_until_github_has_computed_it(tmp_path, no_sleep):
    store, gh = _store(tmp_path), Lazy([pr(7, "DIRTY")], after=1)
    chores.run(gh, store, NOW, slug="o/r")
    assert "conflict:#7" in _incidents(store) and gh.lists == 2 and no_sleep == [chores.SETTLE_WAIT]


def test_the_wait_is_bounded_and_a_still_unknown_pr_is_simply_not_judged(tmp_path, no_sleep):
    store, gh = _store(tmp_path), Lazy([pr(7, "DIRTY")], after=99)
    out = chores.run(gh, store, NOW, slug="o/r")
    assert out["status"] == "ok" and _incidents(store) == {} and gh.lists == chores.SETTLE_TRIES


def test_a_settled_listing_costs_one_call(tmp_path, no_sleep):
    gh = Lazy([pr(7, "CLEAN")], after=0)
    chores.run(gh, _store(tmp_path), NOW, slug="o/r")
    assert gh.lists == 1 and no_sleep == []


# --- the labels the machine needs exist (2026-11-19: agent-pass, needs-human, review-fallback, jr-heal were all
#     missing; every `gh pr edit --add-label` would have raised) ------------------------------------------------

class LabelGh(Gh):
    def __init__(self, prs, labels=(), **kw):
        super().__init__(prs, **kw)
        self.labels = list(labels)

    def __call__(self, *a):
        if a[:2] == ("label", "list"):
            self.calls.append(a)
            return SimpleNamespace(returncode=0, stdout=json.dumps([{"name": n} for n in self.labels]), stderr="")
        if a[:2] == ("label", "create"):
            self.calls.append(a)
            self.labels.append(a[2])
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return super().__call__(*a)


def test_missing_labels_are_created_once_a_day(tmp_path):
    store, gh = _store(tmp_path), LabelGh([pr(1)], labels=["jr-review", "needs-human"])
    out = chores.run(gh, store, NOW, slug="o/r")
    assert sorted(out["labels_created"]) == ["agent-pass", "jr-heal", "review-fallback"]
    chores.run(gh, store, LATER, slug="o/r")
    assert len([c for c in gh.calls if c[:2] == ("label", "list")]) == 1            # once per UTC day
    assert len([c for c in gh.calls if c[:2] == ("label", "create")]) == 3


# --- canary retry (2026-11-19): a Jr content PR the canary did not merge gets another look, once a day -----------
# #1846 (a demand PR) was judged once and never again: chores skip jr/research-*, the tick only refreshes its own
# CONFLICTING tick PRs, and a canary runs only on a pull-request event. "Capped today", a quote page that did
# not answer, a guard fixed on main since: each left the PR waiting for a person.

def check(name, conclusion="SUCCESS", run=900, job=901, status="COMPLETED", workflow="validate"):
    return {"__typename": "CheckRun", "name": name, "status": status, "conclusion": conclusion,
            "detailsUrl": f"https://github.com/o/r/actions/runs/{run}/job/{job}", "workflowName": workflow}


def content(n, branch, checks, **kw):
    return {**pr(n, branch=branch, **kw), "statusCheckRollup": checks}


class RetryGh(RedGh):
    def __call__(self, *a):
        if a[:3] == ("api", "-X", "POST") and a[3].endswith("/rerun"):
            self.calls.append(a)
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return super().__call__(*a)

    def acts(self):
        return [c for c in self.calls if c[:2] == ("run", "rerun") or c[:3] in {("api", "-X", "PUT"), ("api", "-X", "POST")}]


def _flags(tmp_path, **flags):
    f = tmp_path / "autonomy.json"
    f.write_text(json.dumps({"demand_automerge": True, "tick_automerge": True, **flags}))
    return f


def retry(gh, store, tmp_path, now=NOW, dry_run=False, **flags):
    return chores.canary_retry(gh, "o/r", gh.prs, store, now, dry_run, autonomy_path=_flags(tmp_path, **flags))


GREEN_DEMAND = [check("schema"), check("tests"), check("jr-tests"), check("demand-canary", job=950)]


def test_a_demand_pr_behind_main_is_refreshed_with_main_once_a_day(tmp_path):
    gh = RetryGh([content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True)], behind=3)
    store = _store(tmp_path)
    assert retry(gh, store, tmp_path)["update_branch"] == [(1846, H1)]
    assert gh.acts() == [("api", "-X", "PUT", "repos/o/r/pulls/1846/update-branch", "-f", f"expected_head_sha={H1}")]
    again = RetryGh(gh.prs, behind=3)
    assert retry(again, store, tmp_path, now=LATER) == {"update_branch": [], "rerun": [], "failed": []} and again.acts() == []
    tomorrow = RetryGh(gh.prs, behind=3)
    assert retry(tomorrow, store, tmp_path, now="2026-11-20T00:05:00+00:00")["update_branch"] == [(1846, H1)]


def test_a_demand_pr_level_with_main_gets_its_canary_job_run_again(tmp_path):
    gh = RetryGh([content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True)], behind=0)
    assert retry(gh, _store(tmp_path), tmp_path)["rerun"] == [(1846, "900")]
    assert gh.acts() == [("api", "-X", "POST", "repos/o/r/actions/jobs/950/rerun")]


def test_a_failed_guard_reruns_the_failed_jobs_so_the_canary_behind_them_runs_too(tmp_path):
    checks = [check("schema"), check("tests"), check("jr-tests"), check("demand-guard", "FAILURE", job=940),
              check("demand-canary", "SKIPPED", job=950)]
    gh = RetryGh([content(1846, "jr/research-pam-c2", checks, draft=True)], behind=0)
    retry(gh, _store(tmp_path), tmp_path)
    assert gh.acts() == [("run", "rerun", "900", "--failed")]


def test_a_review_routed_tick_pr_is_only_ever_rerun_never_merged_with_main(tmp_path):
    checks = [check("schema"), check("tests"), check("jr-tests"), check("tick-canary", job=960)]
    gh = RetryGh([content(1860, "jr/tick-20261119-0200", checks, labels=("jr-review",))], behind=5)
    retry(gh, _store(tmp_path), tmp_path)
    assert gh.acts() == [("api", "-X", "POST", "repos/o/r/actions/jobs/960/rerun")]     # the tick's refresher owns merges


def test_what_is_left_alone(tmp_path):
    running = [check("schema"), check("tests", status="IN_PROGRESS", conclusion=""), check("demand-canary", job=950)]
    prs = [content(1, "jr/research-a", GREEN_DEMAND, labels=("needs-human",)),          # a person was asked
           content(2, "jr/research-b", running),                                          # CI still running
           content(3, "jr/research-c", []),                                               # nothing ever ran
           content(4, "jr/research-d", GREEN_DEMAND, fork=True),
           content(5, "jr/research-e", GREEN_DEMAND, base="feat/x"),
           content(6, "jr/tick-20261119-0500", GREEN_DEMAND),                             # AUTO route: merges itself
           content(7, "feat/x", GREEN_DEMAND)]                                            # a code PR: the sweep's
    gh = RetryGh(prs, behind=3)
    assert retry(gh, _store(tmp_path), tmp_path) == {"update_branch": [], "rerun": [], "failed": []}
    assert gh.acts() == []


def test_a_lane_whose_switch_is_off_is_never_retried(tmp_path):
    checks = [check("schema"), check("tests"), check("jr-tests"), check("tick-canary", job=960)]
    prs = [content(1860, "jr/tick-20261119-0200", checks, labels=("jr-review",)),
           content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True)]
    gh = RetryGh(prs, behind=0)
    out = retry(gh, _store(tmp_path), tmp_path, tick_automerge=False)
    assert out["rerun"] == [(1846, "900")]
    off = RetryGh(prs, behind=0)
    assert retry(off, _store(tmp_path / "x"), tmp_path, tick_automerge=False, demand_automerge=False)["rerun"] == []
    (tmp_path / "autonomy.json").write_text("not json")
    assert chores.canary_retry(off, "o/r", prs, _store(tmp_path / "y"), NOW, False, autonomy_path=tmp_path / "autonomy.json")["rerun"] == []


def test_at_most_two_retries_a_tick_oldest_first_and_the_rest_come_next_hour(tmp_path):
    prs = [content(n, f"jr/research-{n}", GREEN_DEMAND, draft=True) for n in (30, 10, 20)]
    store = _store(tmp_path)
    gh = RetryGh(prs, behind=1)
    assert [n for n, _ in retry(gh, store, tmp_path)["update_branch"]] == [10, 20]
    nxt = RetryGh(prs, behind=1)
    assert [n for n, _ in retry(nxt, store, tmp_path, now=LATER)["update_branch"]] == [30]


def test_a_pr_whose_fix_the_delegate_is_working_on_is_never_moved_under_it(tmp_path):
    store = _store(tmp_path)
    store.record(cw.pr_fix_verdict("conflict", 1846, "jr/research-pam-c2", H1), NOW)
    assert store.claim(NOW, allow_pr_fix=True)
    gh = RetryGh([content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True)], behind=3)
    assert retry(gh, store, tmp_path, now=LATER)["update_branch"] == [] and gh.acts() == []


def test_a_dry_run_names_the_retry_and_does_and_remembers_nothing(tmp_path):
    gh = RetryGh([content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True)], behind=3)
    store = _store(tmp_path)
    assert retry(gh, store, tmp_path, dry_run=True)["update_branch"] == [(1846, H1)] and gh.acts() == []
    assert "canary_retry" not in store._load()


def test_a_refused_retry_is_reported_remembered_and_never_stops_the_others(tmp_path):
    class Refusing(RetryGh):
        def __call__(self, *a):
            if a[:3] == ("api", "-X", "PUT") and "/pulls/10/" in a[3]:
                self.calls.append(a)
                return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 422: merge conflict")
            return super().__call__(*a)
    prs = [content(n, f"jr/research-{n}", GREEN_DEMAND, draft=True) for n in (10, 20)]
    store = _store(tmp_path)
    out = retry(Refusing(prs, behind=1), store, tmp_path)
    assert out["failed"] == [10] and out["update_branch"] == [(20, H1)]
    assert retry(Refusing(prs, behind=1), store, tmp_path, now=LATER) == {"update_branch": [], "rerun": [], "failed": []}


def test_the_chores_run_the_retry_and_report_it(tmp_path):
    gh = RetryGh([content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True)], behind=3)
    out = chores.run(gh, _store(tmp_path), NOW, slug="o/r", autonomy_path=_flags(tmp_path))
    assert out["status"] == "ok" and out["canary_retries"] == [1846]
    dry = chores.run(RetryGh(gh.prs, behind=3), _store(tmp_path / "d"), NOW, slug="o/r", dry_run=True, autonomy_path=_flags(tmp_path))
    assert "canary retry #1846 (merge main)" in dry["would"]


def test_a_red_required_check_belongs_to_red_prs_not_to_the_retry(tmp_path):
    checks = [check("schema"), check("tests", "FAILURE", job=930), check("jr-tests"), check("demand-canary", "SKIPPED", job=950)]
    gh = RetryGh([content(1846, "jr/research-pam-c2", checks)], behind=3)                # not a draft: red_prs has it
    assert retry(gh, _store(tmp_path), tmp_path) == {"update_branch": [], "rerun": [], "failed": []} and gh.acts() == []


# --- review BLOCK of #1874: the tick's GitHub budget can end the run between two calls ---------------------------

class Budget(Exception):
    pass


def test_a_retry_cut_short_by_the_call_budget_is_still_remembered_for_the_day(tmp_path):
    class Limited(RetryGh):
        def __call__(self, *a):
            if a[:3] == ("api", "-X", "PUT"):
                self.calls.append(a)
                raise Budget("call budget spent")            # the PUT left; nothing after it ran
            return super().__call__(*a)
    prs = [content(n, f"jr/research-{n}", GREEN_DEMAND, draft=True) for n in (10, 20)]
    store = _store(tmp_path)
    gh = Limited(prs, behind=1)
    with pytest.raises(Budget):
        retry(gh, store, tmp_path)
    assert store._load()["canary_retry"] == {"10": "2026-11-19"}
    nxt = RetryGh(prs, behind=1)
    assert [n for n, _ in retry(nxt, store, tmp_path, now=LATER)["update_branch"]] == [20]     # 10 is not sent again


def test_the_retry_runs_after_the_reruns_red_prs_already_remembered(tmp_path):
    prs = [tick_pr(28, [red()]), content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True)]
    gh = RetryGh(prs, behind=3)
    chores.run(gh, _store(tmp_path), NOW, slug="o/r", autonomy_path=_flags(tmp_path))
    acts = gh.acts()
    assert acts.index(("run", "rerun", "111", "--failed")) < acts.index(
        ("api", "-X", "PUT", "repos/o/r/pulls/1846/update-branch", "-f", f"expected_head_sha={H1}"))


def test_the_retry_never_overwrites_what_the_other_chores_wrote_to_the_store(tmp_path):
    prs = [tick_pr(28, [red()]), content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True)]
    store = _store(tmp_path)
    chores.run(RetryGh(prs, behind=3), store, NOW, slug="o/r", autonomy_path=_flags(tmp_path))
    data = store._load()
    assert data["canary_retry"] == {"1846": "2026-11-19"} and len(data["reruns"]) == 1


def test_a_failure_in_another_workflows_run_is_not_what_gets_rerun(tmp_path):
    checks = [check("agent-review", "FAILURE", run=700, job=701), check("schema"), check("tests"), check("jr-tests"),
              check("demand-canary", job=950)]
    gh = RetryGh([content(1846, "jr/research-pam-c2", checks, draft=True)], behind=0)
    retry(gh, _store(tmp_path), tmp_path)
    assert gh.acts() == [("api", "-X", "POST", "repos/o/r/actions/jobs/950/rerun")]


def test_a_draft_demand_pr_with_a_red_required_check_is_the_retrys_since_red_prs_skips_drafts(tmp_path):
    checks = [check("schema"), check("tests", "FAILURE", job=930), check("jr-tests"), check("demand-canary", "SKIPPED", job=950)]
    gh = RetryGh([content(1846, "jr/research-pam-c2", checks, draft=True)], behind=3)
    assert retry(gh, _store(tmp_path), tmp_path)["update_branch"] == [(1846, H1)]
    level = RetryGh([content(1846, "jr/research-pam-c2", checks, draft=True)], behind=0)
    retry(level, _store(tmp_path / "l"), tmp_path)
    assert level.acts() == [("run", "rerun", "900", "--failed")]


def test_a_pr_without_its_lanes_canary_check_is_left_alone(tmp_path):
    gh = RetryGh([content(1846, "jr/research-pam-c2", [check("schema"), check("tests"), check("jr-tests")], draft=True)], behind=3)
    assert retry(gh, _store(tmp_path), tmp_path) == {"update_branch": [], "rerun": [], "failed": []}


# --- 2nd review of #1874 (notes): the memory trim and a failure that is not in the canary's way ------------------

def test_the_days_memory_keeps_every_pr_of_today_whatever_its_number_and_drops_older_days(tmp_path):
    store = _store(tmp_path)
    data = store._load()
    data["canary_retry"] = {**{str(n): "2026-11-19" for n in range(2000, 2400)}, "1846": "2026-11-19", "7": "2026-11-18"}
    store._save(data)
    gh = RetryGh([content(1846, "jr/research-pam-c2", GREEN_DEMAND, draft=True),
                  content(1900, "jr/research-other", GREEN_DEMAND, draft=True)], behind=3)
    assert [n for n, _ in retry(gh, store, tmp_path)["update_branch"]] == [1900]          # 1846 already had today's
    kept = store._load()["canary_retry"]
    assert kept["1846"] == "2026-11-19" and kept["1900"] == "2026-11-19" and "7" not in kept and len(kept) == 402


def test_a_failure_beside_a_canary_that_ran_reruns_the_canary_not_the_failed_job(tmp_path):
    checks = [check("schema"), check("tests"), check("jr-tests"), check("sources-live", "FAILURE", job=970),
              check("demand-canary", "SUCCESS", job=950)]
    gh = RetryGh([content(1846, "jr/research-pam-c2", checks, draft=True)], behind=0)
    retry(gh, _store(tmp_path), tmp_path)
    assert gh.acts() == [("api", "-X", "POST", "repos/o/r/actions/jobs/950/rerun")]


def test_the_fix_prompt_tells_the_agent_how_to_correct_a_pr_description_and_to_leave_a_conflict_job_small():
    # 2026-11-19: 8 PRs were blocked on a future check tagged [REAL] in their description, and #1840 was blocked
    # again after its code fix because the description still told the old mechanism. The fix agent could push
    # commits but had no way to change a description, so those blocks could never clear.
    prompt = (Path(chores.__file__).resolve().parent.parent / "docs" / "ops" / "HEAL-PROMPT.md").read_text()
    section = prompt[prompt.index("## When `INCIDENT.context.check` starts with `conflict:`"):]
    assert "`PR_DESCRIPTION`" in section and "the relay replaces" in section
    assert "`[REAL]` only on something already observed" in section
    assert "git commit --allow-empty" in section                       # a verdict is tied to the head
    assert "do not refactor or split files" in section                 # the 516-line split the relay refused
    assert "Never create a virtualenv" in prompt and "`PYTHON`" in prompt   # /tmp filled up and reviews stopped


# --- Jr never parks a PR on a person (2026-11-19) ----------------------------------------------------------------

class WriteGh(Gh):
    """GitHub accepting Jr's writes (label, comment, close), as the real one does."""
    def __call__(self, *a):
        if a[:2] in (("pr", "edit"), ("pr", "comment"), ("pr", "close")):
            self.calls.append(a)
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return super().__call__(*a)


def _third_block(tmp_path, branch, gh_cls=Gh):
    store = _store(tmp_path)
    for day in ("2026-11-15", "2026-11-16"):                                 # two fix rounds that did not end it
        rec = store.record(cw.pr_fix_verdict("review-fix", 11, branch, H1), f"{day}T09:00:00+00:00")
        data = store._load()
        data["incidents"][rec["id"]]["state"] = "resolved"
        store._save(data)
    gh = gh_cls([pr(11, branch=branch, labels=["needs-human"], head=H1)], comments={11: [block(H1)]})
    out = chores.run(gh, store, NOW, slug="o/r")
    return store, gh, out


def test_the_third_block_on_a_persons_pr_is_given_up_with_one_comment_and_the_pr_stays_open(tmp_path):
    store, gh, out = _third_block(tmp_path, "feat/x")
    rec = _incidents(store)["review-fix:#11"]
    assert rec["state"] == "abandoned"
    said = [c for c in gh.calls if c[:2] == ("pr", "comment")]
    assert len(said) == 1 and said[0][2] == "11" and "Nobody is waited on" in said[0][-1]
    assert not [c for c in gh.calls if c[:2] == ("pr", "close")]
    again = Gh(gh.prs, comments=gh.comments)
    chores.run(again, store, LATER, slug="o/r")                              # next tick: said once, never again
    assert not [c for c in again.calls if c[:2] in {("pr", "comment"), ("pr", "close")}]
    assert store.claim(LATER, allow_pr_fix=True) is None                     # and never handed to the delegate


def test_the_third_block_on_jrs_own_heal_pr_closes_it_as_a_timeout(tmp_path):
    """Slice 2 PR D (2026-11-29): the close is the timeout shape (label, marker + reason, close), never a bare close."""
    import pending_prs
    store, gh, out = _third_block(tmp_path, "jr/heal-0cf1acb95f79", gh_cls=WriteGh)
    writes = [c for c in gh.calls if c[:2] in {("pr", "edit"), ("pr", "comment"), ("pr", "close")}]
    assert [c[:3] for c in writes] == [("pr", "edit", "11"), ("pr", "comment", "11"), ("pr", "close", "11")]
    body = writes[1][-1]
    assert pending_prs.TIMEOUT_MARKER in body and pending_prs.GAVE_UP_REASON in body and "Jr stops here" in body


def test_a_pause_is_named_in_the_daily_line_only_on_its_own_day(tmp_path):
    store = _store(tmp_path)
    data = store._load()
    data.update(halted=True, halted_day="2026-11-19")
    store._save(data)
    assert "self-heal paused until 00:00 UTC" in _day(store, Gh([], merged=[]), 19)


# --- the scoreboard measures Jr, not people (2026-11-19) ------------------------------------------------------
# The first daily line read "by a person 18 · waiting 6 → 0/7": the 18 were a person's own infrastructure PRs and
# the 6 were a person's PRs blocked by review. Under that rule one ordinary merge by anyone, or one human PR left
# open a day, reset the count for good: it could never reach 7 while anybody worked on the repository.

def test_people_merging_and_holding_their_own_prs_never_break_a_self_sufficient_day(tmp_path):
    store = _store(tmp_path)
    prs = [pr(1840, branch="feat/analytics", labels=["needs-human"], created="2026-11-17T00:00:00Z"),   # a person's, blocked
           pr(1852, branch="perf/inline-css", created="2026-11-16T00:00:00Z")]                           # a person's, idle
    gh = Gh(prs, merged=merged("fcavalcantirj", "fcavalcantirj") + merged_jr("espatlas-jr", "github-actions[bot]"))
    line = _day(store, gh, 19)
    assert "self-sufficient 1/7 days" in line and "nothing of Jr's waits on a person" in line
    assert "merged by Jr 2" in line and "Jr's PRs merged by a person 0" in line
    assert "people's own: 2 merged, 2 open (1 blocked by review)" in line
    row = store._load()["scoreboard"][-1]
    assert row["ok"] is True and row["by_person"] == 0 and row["own_merged"] == 2 and row["own_open"] == 2


@pytest.mark.parametrize("branch", ["jr/tick-20261119-0100", "jr/research-pam-abc", "jr/heal-0cf1acb95f79"])
def test_a_person_merging_any_of_jrs_own_prs_breaks_the_day(tmp_path, branch):
    line = _day(_store(tmp_path), Gh([], merged=merged_jr("fcavalcantirj", branch=branch)), 19)
    assert "Jr's PRs merged by a person 1" in line and "self-sufficient 0/7 days" in line


def test_the_machine_merging_a_persons_pr_is_jrs_work(tmp_path):
    line = _day(_store(tmp_path), Gh([], merged=merged("github-actions[bot]", "espatlas-jr")), 19)
    assert "merged by Jr 2" in line and "self-sufficient 1/7 days" in line


def test_jrs_own_pr_labelled_needs_human_still_breaks_the_day(tmp_path):
    labelled = [pr(1897, branch="jr/heal-0cf1acb95f79", labels=["needs-human"])]
    assert "self-sufficient 0/7 days" in _day(_store(tmp_path / "b"), Gh(labelled, merged=[]), 19)



# --- Jr's own tick PRs never wait for a person (2026-11-19) -------------------------------------------------------
# A review-routed tick PR the evidence check cannot vouch for sat open until a person reviewed it: on Nov 19 four
# of them were 25 to 38 hours old. Jr now closes such a PR itself after EXPIRE_HOURS, with the reasons, and keeps
# the ones that ARE eligible: those only wait for the tick canary's next run (no daily cap since 2026-12-10).

OLD, YOUNG = "2026-11-16T10:00:00Z", "2026-11-18T10:00:00Z"            # 74 h and 26 h before NOW


def review_tick(n, created=OLD, labels=("jr-review",), **kw):
    return pr(n, branch=f"jr/tick-202611{n % 28 + 1:02d}-0700", labels=labels, created=created, **kw)


class ExpGh(Gh):
    label_ok = True
    unlabel_ok = True
    comment_ok = True
    close_ok = True
    view_ok = True

    def __call__(self, *a):
        if a[:1] == ("api",) and str(a[1]).endswith("/comments") and getattr(self, "comments_seq", None):
            n = int(a[1].split("/issues/")[1].split("/")[0])
            seq = self.comments_seq.get(n)
            if seq:
                self.calls.append(a)
                got = seq.pop(0) if len(seq) > 1 else seq[0]
                if got == "fail":
                    return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
                return SimpleNamespace(returncode=0, stdout=json.dumps(got), stderr="")
        if a[:2] == ("pr", "view") and "--json" in a and "headRefOid" in a[a.index("--json") + 1]:
            self.calls.append(a)
            n = int(a[2])
            listed = next((p for p in self.prs if p.get("number") == n), {})
            doc = {"headRefOid": getattr(self, "heads", {}).get(n, listed.get("headRefOid")),
                   "state": self.states.get(n, "OPEN"), "isDraft": getattr(self, "drafts", {}).get(n, bool(listed.get("isDraft"))),
                   "baseRefName": getattr(self, "bases", {}).get(n, listed.get("baseRefName")),
                   "labels": listed.get("labels") or [], "statusCheckRollup": listed.get("statusCheckRollup") or []}
            seq = getattr(self, "view_seq", {}).get(n)
            step = seq.pop(0) if seq else {}
            if not self.view_ok or step == "fail":
                return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
            return SimpleNamespace(returncode=0, stdout=json.dumps({**doc, **step}), stderr="")
        if a[:2] in (("pr", "close"), ("pr", "comment"), ("pr", "edit")):
            self.calls.append(a)
            ok = {("pr", "edit"): self.unlabel_ok if "--remove-label" in a else self.label_ok,
                  ("pr", "comment"): self.comment_ok, ("pr", "close"): self.close_ok}[a[:2]]
            return SimpleNamespace(returncode=0 if ok else 1, stdout="", stderr="" if ok else "HTTP 502")
        return super().__call__(*a)

    def closed(self):
        return [int(c[2]) for c in self.calls if c[:2] == ("pr", "close")]


def expire(gh, verdicts, now=NOW, dry_run=False):
    """`verdicts`: {branch suffix or pr number: problems list | Exception}."""
    fetched = []
    def guard(repo, *, base, head, branch):
        got = verdicts.get(branch, [])
        if isinstance(got, Exception):
            raise got
        return got, ["E1 …"]
    out = chores.expire_tick_prs(gh, gh.prs, now, dry_run, guard=guard, fetch=lambda b: fetched.append(b))
    return out, fetched


def test_a_review_tick_pr_the_guard_cannot_vouch_for_is_closed_after_three_days_with_the_reasons(tmp_path):
    p = review_tick(1828)
    gh = ExpGh([p])
    out, fetched = expire(gh, {p["headRefName"]: ["E1 data/recipes/lilygo-t-deck__esp32-template/recipe.md: no evidence receipt"]})
    assert out["closed"] == [1828] and gh.closed() == [1828] and fetched == [p["headRefName"]]
    text = next(c for c in gh.calls if c[:2] == ("pr", "comment"))[-1]
    assert "no evidence receipt" in text and "72 h" in text and "7 days" in text


def test_an_eligible_one_is_kept_whatever_its_age_and_a_young_one_is_not_even_looked_at(tmp_path):
    old_ok, young = review_tick(1827), review_tick(1875, created=YOUNG)
    gh = ExpGh([old_ok, young])
    out, fetched = expire(gh, {young["headRefName"]: ["E1 no receipt"]})
    assert out == {"closed": [], "kept": [1827], "unreadable": []} and gh.closed() == []
    assert fetched == [old_ok["headRefName"]]


def test_an_unreadable_upstream_or_fetch_never_closes_anything(tmp_path):
    p = review_tick(1839)
    gh = ExpGh([p])
    out, _ = expire(gh, {p["headRefName"]: RuntimeError("GitHub API: HTTP 502")})
    assert out == {"closed": [], "kept": [], "unreadable": [1839]} and gh.closed() == []


def test_an_unreadable_or_eligible_oldest_pr_never_starves_the_ones_behind_it(tmp_path):
    """Outside review 2026-12-10: only the two oldest were ever looked at, so one unreadable or eligible head kept
    every younger expired PR open for good. Every expired PR is judged, oldest first; still at most two closes."""
    prs = [review_tick(n, created=f"2026-11-1{n}T10:00:00Z") for n in (1, 2, 3, 4, 5)]
    verdicts = {prs[0]["headRefName"]: RuntimeError("HTTP 502"), prs[1]["headRefName"]: []}
    verdicts.update({p["headRefName"]: ["E1 no receipt"] for p in prs[2:]})
    gh = ExpGh(prs)
    out, fetched = expire(gh, verdicts)
    assert out == {"closed": [3, 4], "kept": [2], "unreadable": [1]} and gh.closed() == [3, 4]
    assert fetched == [p["headRefName"] for p in prs[:4]]           # stops once two are closed


def test_a_failed_close_never_uses_up_a_close_of_the_tick(tmp_path):
    prs = [review_tick(n, created=f"2026-11-1{n}T10:00:00Z") for n in (1, 2, 3)]
    gh = ExpGh(prs)
    gh.close_ok = False
    out, _ = expire(gh, {p["headRefName"]: ["E1 no receipt"] for p in prs})
    assert out["closed"] == [] and out["unreadable"] == [1, 2, 3]


def test_only_review_routed_tick_prs_of_this_repo_on_main_are_ever_closed(tmp_path):
    bad = ["E1 no receipt"]
    prs = [review_tick(1, labels=()),                                     # AUTO route: merges itself
           review_tick(2, draft=True), review_tick(3, fork=True), review_tick(4, base="feat/x"),
           pr(5, branch="jr/research-pam-x", labels=["jr-review"], created=OLD),    # demand: its own lane
           pr(6, branch="jr/heal-abc", labels=["jr-review"], created=OLD),          # heal: the agent review
           pr(7, branch="feat/x", labels=["jr-review"], created=OLD)]               # a person's
    gh = ExpGh(prs)
    out, fetched = expire(gh, {p["headRefName"]: bad for p in prs})
    assert out["closed"] == [] and fetched == [] and gh.closed() == []


def test_at_most_two_a_tick_oldest_first_and_a_dry_run_closes_nothing(tmp_path):
    prs = [review_tick(30, created="2026-11-15T10:00:00Z"), review_tick(10, created="2026-11-13T10:00:00Z"),
           review_tick(20, created="2026-11-14T10:00:00Z")]
    bad = {p["headRefName"]: ["E1 no receipt"] for p in prs}
    gh = ExpGh(prs)
    assert expire(gh, bad)[0]["closed"] == [10, 20]
    dry = ExpGh(prs)
    assert expire(dry, bad, dry_run=True)[0]["closed"] == [10, 20] and dry.closed() == []


def test_the_chores_run_the_expiry_and_report_it(tmp_path, monkeypatch):
    p = review_tick(1828)
    monkeypatch.setattr(chores, "_guard", lambda repo, *, base, head, branch: (["E1 no receipt"], []))
    monkeypatch.setattr(chores, "_fetch_branch", lambda branch: None)
    gh = ExpGh([p])
    out = chores.run(gh, _store(tmp_path), NOW, slug="o/r")
    assert out["status"] == "ok" and out["expired"] == [1828] and gh.closed() == [1828]
    dry = chores.run(ExpGh([p]), _store(tmp_path / "d"), NOW, slug="o/r", dry_run=True)
    assert "close tick PR #1828 (72 h, not eligible)" in dry["would"]


def test_jrs_queued_tick_prs_are_shown_but_are_not_waiting_on_a_person(tmp_path):
    # an eligible tick PR waits for the canary's next run, a not-eligible one for its own expiry: Jr's queue
    prs = [review_tick(1827), review_tick(1875, created=YOUNG)]
    line = _day(_store(tmp_path), Gh(prs, merged=merged_jr("espatlas-jr")), 19)
    assert "self-sufficient 1/7 days" in line and "nothing of Jr's waits on a person" in line
    assert "Jr's own queue: 2 open (oldest #1827, 74 h)" in line


# --- the tick says so when the backup reviewer answers nothing (2026-11-19) ---------------------------------------

def test_a_backup_reviewer_that_gave_no_verdict_today_is_a_warning_in_the_chores_output(tmp_path):
    state = tmp_path / "agent-review.json"
    state.write_text(json.dumps({"fallback_empty": {"day": "2026-11-19", "prs": [1840, 1843]}}))
    line = chores.review_lane_warning(NOW, state)
    assert "#1840, #1843" in line and "NO verdict today" in line and "credit" in line
    assert chores.review_lane_warning("2026-11-20T12:05:00+00:00", state) is None       # yesterday's is not today's
    assert chores.review_lane_warning(NOW, tmp_path / "missing.json") is None
    state.write_text("not json")
    assert chores.review_lane_warning(NOW, state) is None


def test_the_chores_carry_that_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(chores, "review_lane_warning", lambda now, state_path=None: "the backup reviewer … NO verdict today")
    out = chores.run(Gh([]), _store(tmp_path), NOW, slug="o/r")
    assert out["warnings"] == ["the backup reviewer … NO verdict today"]
    monkeypatch.setattr(chores, "review_lane_warning", lambda now, state_path=None: None)
    assert chores.run(Gh([]), _store(tmp_path / "b"), NOW, slug="o/r")["warnings"] == []


def test_the_tick_line_carries_the_chores_warnings(tmp_path):
    from test_tick import git_ok, gh_ok, run

    def chores_runner(gh, now, dry_run):
        return {"status": "ok", "recorded": [], "warnings": ["the backup reviewer was asked and gave NO verdict today (#1840)"]}
    r = run(git=git_ok(tmp_path), gh=gh_ok(rate="120"), chores_runner=chores_runner, notifier=lambda m: None)
    assert any("backup reviewer was asked and gave NO verdict" in w for w in r.warnings)


# --- a self-sufficient day is a day the catalog grew (2026-11-21) -----------------------------------------------
# Nov 20 counted 36 merges by Jr, none by a person, nothing waiting: by the old rule a good day. Every one of those
# merges was bookkeeping (the ledger, telemetry); the catalog stayed at 170 firmware / 348 recipes and every lane
# yielded 0 for 24 ticks. Seven such days would have read SELF-SUFFICIENT with nothing added.

def _clean():
    return Gh([], merged=merged("espatlas-jr", "github-actions[bot]"))


def test_a_day_the_catalog_did_not_grow_is_not_self_sufficient(tmp_path, monkeypatch):
    monkeypatch.setattr(chores, "TREND", write_trend(tmp_path / "t.jsonl", [trend_row("2026-11-18"), trend_row("2026-11-19")]))
    store = _store(tmp_path)
    line = _day(store, _clean(), 19)
    assert "catalog did not grow (2026-11-18→2026-11-19)" in line and "self-sufficient 0/7 days" in line
    row = store._load()["scoreboard"][-1]
    assert row["ok"] is False and row["grew"] == 0 and row["by_person"] == 0 and row["waiting"] == 0


def test_any_new_firmware_recipe_board_or_filled_board_field_is_growth(tmp_path, monkeypatch):
    for i, change in enumerate((dict(firmware=171), dict(recipes=349), dict(zero_fw=60),
                                dict(with_fw=63, zero_fw=58, recipes=349), dict(usb=67))):
        monkeypatch.setattr(chores, "TREND", write_trend(tmp_path / f"t{i}.jsonl",
                                                         [trend_row("2026-11-18"), trend_row("2026-11-19", **change)]))
        (tmp_path / f"s{i}").mkdir()
        store = _store(tmp_path / f"s{i}")
        line = _day(store, _clean(), 19)
        assert "self-sufficient 1/7 days" in line and "catalog +" in line, change


def test_growth_is_measured_up_to_todays_trend_row_and_a_missing_or_broken_trend_proves_nothing(tmp_path, monkeypatch):
    cases = {
        "no trend row for 2026-11-19": [trend_row("2026-11-17"), trend_row("2026-11-18", firmware=171)],
        "fewer than two trend rows": [trend_row("2026-11-19")],
        "catalog growth unreadable": None,
    }
    for i, (says, rows) in enumerate(cases.items()):
        path = tmp_path / f"t{i}.jsonl"
        if rows is None:
            path.write_text("{not json\n", encoding="utf-8")
        else:
            write_trend(path, rows)
        monkeypatch.setattr(chores, "TREND", path)
        line = _day(_store(tmp_path / f"s{i}"), _clean(), 19)
        assert says in line and "self-sufficient 0/7 days" in line, says
    monkeypatch.setattr(chores, "TREND", tmp_path / "absent.jsonl")
    assert "self-sufficient 0/7 days" in _day(_store(tmp_path / "s9"), _clean(), 19)


def test_a_catalog_that_shrank_is_not_growth(tmp_path, monkeypatch):
    monkeypatch.setattr(chores, "TREND", write_trend(tmp_path / "t.jsonl", [trend_row("2026-11-18"), trend_row("2026-11-19", recipes=347)]))
    line = _day(_store(tmp_path), _clean(), 19)
    assert "catalog -1 (2026-11-18→2026-11-19)" in line and "self-sufficient 0/7 days" in line


def test_the_growth_rule_reads_the_newest_row_per_day_in_date_order(tmp_path, monkeypatch):
    rows = [trend_row("2026-11-19", firmware=172), trend_row("2026-11-18"), trend_row("2026-11-19", firmware=171)]
    monkeypatch.setattr(chores, "TREND", write_trend(tmp_path / "t.jsonl", rows))     # an appended re-run of the 19th
    assert "catalog +1 (2026-11-18→2026-11-19)" in _day(_store(tmp_path), _clean(), 19)


# --- a fix that lands on main through ANY PR reaches the red PR (2026-11-25) ------------------------------------
# Measured: #2053 went red on a test main fixed at 18:35Z through #2084 (not a Jr heal). red_prs had already used
# its one merge of main for that failure, and a second one only followed a MERGED Jr heal, so #2053 stayed red and
# its incident was abandoned with the fix already on main.

class MainGreenGh(RedGh):
    def __init__(self, prs, main_conclusion="success", **kw):
        super().__init__(prs, **kw)
        self.main_conclusion = main_conclusion

    def __call__(self, *a):
        if a[:1] == ("api",) and "/commits/main/check-runs" in a[1]:
            self.calls.append(a)
            runs = [] if self.main_conclusion is None else [
                {"name": "tests", "status": "completed", "conclusion": self.main_conclusion, "started_at": "2026-11-19T13:00:00Z"}]
            return SimpleNamespace(returncode=0, stdout=json.dumps({"check_runs": runs}), stderr="")
        return super().__call__(*a)


def _puts(gh):
    return [c for c in gh.calls if c[:3] == ("api", "-X", "PUT")]


def test_a_red_pr_gets_main_again_once_a_day_when_main_is_green_on_that_check(tmp_path):
    store = _store(tmp_path)
    chores.run(RedGh([tick_pr(28, [red()])], behind=3), store, NOW, slug="o/r")                 # rerun first
    chores.run(RedGh([tick_pr(28, [red()])], behind=3), store, LATER, slug="o/r")               # first merge of main
    gh = MainGreenGh([tick_pr(28, [red()], head=H2)], behind=2)
    chores.run(gh, store, "2026-11-19T15:05:00+00:00", slug="o/r")
    assert _puts(gh) == [("api", "-X", "PUT", "repos/o/r/pulls/28/update-branch", "-f", f"expected_head_sha={H2}")]
    gh2 = MainGreenGh([tick_pr(28, [red()], head=H2)], behind=2)
    chores.run(gh2, store, "2026-11-19T16:05:00+00:00", slug="o/r")
    assert _puts(gh2) == []                                                                    # once per UTC day


def test_no_second_merge_of_main_while_main_is_red_or_unreadable_on_that_check(tmp_path):
    for conclusion in ("failure", None):
        store = _store(tmp_path / str(conclusion))
        chores.run(RedGh([tick_pr(28, [red()])], behind=3), store, NOW, slug="o/r")
        chores.run(RedGh([tick_pr(28, [red()])], behind=3), store, LATER, slug="o/r")
        gh = MainGreenGh([tick_pr(28, [red()], head=H2)], main_conclusion=conclusion, behind=2)
        chores.run(gh, store, "2026-11-19T15:05:00+00:00", slug="o/r")
        assert _puts(gh) == []


# --- a green, armed demand snapshot that fell behind main gets main merged in (2026-11-26) ------------------------
# Its owner is the publisher's auto-merge; with strict protection a BEHIND PR never merges by itself (#2057 sat
# BEHIND for 22 h). Once per PR per UTC day, only when every required check passed and the merge is armed.

def _snap(n=2057, behind=True, armed=True, checks=None, branch="jr/demand-20261124-1115"):
    p = pr(n, branch=branch, head=H1)
    p["mergeStateStatus"] = "BEHIND" if behind else "CLEAN"
    p["autoMergeRequest"] = {"enabledAt": "2026-11-24T11:16:29Z"} if armed else None
    p["statusCheckRollup"] = checks if checks is not None else [
        {"name": n_, "conclusion": "SUCCESS", "status": "COMPLETED", "detailsUrl": "https://github.com/o/r/actions/runs/1/job/2"}
        for n_ in ("schema", "tests", "jr-tests")]
    return p


def test_a_green_armed_snapshot_behind_main_is_updated_once_a_day(tmp_path):
    store, gh = _store(tmp_path), RedGh([_snap()])
    chores.run(gh, store, NOW, slug="o/r")
    chores.run(gh, store, LATER, slug="o/r")
    puts = [c for c in gh.calls if c[:3] == ("api", "-X", "PUT")]
    assert puts == [("api", "-X", "PUT", "repos/o/r/pulls/2057/update-branch", "-f", f"expected_head_sha={H1}")]


@pytest.mark.parametrize("kw", [{"behind": False}, {"armed": False},
                                {"checks": [red("tests")]}, {"branch": "feat/x"}])
def test_no_update_when_not_behind_not_armed_red_or_not_a_snapshot(tmp_path, kw):
    store, gh = _store(tmp_path), RedGh([_snap(**kw)])
    chores.run(gh, store, NOW, slug="o/r")
    assert not [c for c in gh.calls if c[:3] == ("api", "-X", "PUT") and "/2057/" in c[3]]


def test_a_conflicting_demand_snapshot_is_never_a_heal_job(tmp_path):
    """Observed 2026-11-26 (heal state on the runner, abandoned_at 23:00Z): 2ebbc311 dispatched a heal twice for #2057 (jr/demand-*); the relay may never touch
    docs/demand/, so it could only fail and 'give up'. The demand runner's superseded-close owns it."""
    store = _store(tmp_path)
    p = pr(2057, "DIRTY", branch="jr/demand-20261124-1115")
    chores.run(Gh([p]), store, NOW, slug="o/r")
    assert not any(k.startswith("conflict:#2057") for k in _incidents(store))
    chores.run(Gh([pr(40, "DIRTY", branch="feat/z")]), store, LATER, slug="o/r")
    assert "conflict:#40" in _incidents(store)                                 # a code PR still gets its fix job


# --- an expiry is a timeout with a 7-day cooldown, never a 30-day veto (Jr full-autonomy slice 1, 2026-11-29) -----
# Only a person's close vetoes. Jr's own 72 h expiry posts the jr-timeout label, then the coordinator marker with
# reason=expired, then closes: jr/pending_prs.py holds the firmware 7 days (the receipt-failing recipe is not
# re-proposed every 72 h) and releases it on day 8.

def _replayed(gh, n):
    """The closed PR as GitHub would list it after Jr's own calls: its labels and comments, by Jr's bot."""
    labels = []
    for c in gh.calls:
        if c[:2] == ("pr", "edit") and str(n) in c and "--add-label" in c:
            labels.append({"name": c[c.index("--add-label") + 1]})
        if c[:2] == ("pr", "edit") and str(n) in c and "--remove-label" in c:
            labels = [l for l in labels if l["name"] != c[c.index("--remove-label") + 1]]
    comments = [{"author": {"login": "espatlas-jr"}, "body": c[c.index("--body") + 1]}
                for c in gh.calls if c[:2] == ("pr", "comment") and str(n) in c]
    return {"labels": labels, "comments": comments}


def test_an_expiry_labels_then_marks_then_closes_and_is_a_coordinator_timeout_not_a_veto(tmp_path):
    import pending_prs
    p = review_tick(1828)
    gh = ExpGh([p])
    out, _ = expire(gh, {p["headRefName"]: ["E1 no receipt"]})
    assert out["closed"] == [1828]
    order = [c[:2] for c in gh.calls if c[:2] in (("pr", "edit"), ("pr", "comment"), ("pr", "close"))]
    assert order == [("pr", "edit"), ("pr", "comment"), ("pr", "close")]
    replay = _replayed(gh, 1828)
    assert pending_prs.coordinator_timeout(replay) and pending_prs.expired_timeout(replay)


def test_a_label_that_cannot_be_set_closes_nothing(tmp_path):
    p = review_tick(1828)
    gh = ExpGh([p])
    gh.label_ok = False
    out, _ = expire(gh, {p["headRefName"]: ["E1 no receipt"]})
    assert out["closed"] == [] and out["unreadable"] == [1828] and gh.closed() == []
    assert not any(c[:2] == ("pr", "comment") for c in gh.calls)


def test_a_marker_comment_that_fails_closes_nothing(tmp_path):
    """Review BLOCK of #2214: the label alone is not a timeout. pending_prs needs the label AND the coordinator's
    marker comment; a close after a failed comment would read as a person's 30-day veto."""
    p = review_tick(1828)
    gh = ExpGh([p])
    gh.comment_ok = False
    out, _ = expire(gh, {p["headRefName"]: ["E1 no receipt"]})
    assert out["closed"] == [] and out["unreadable"] == [1828] and gh.closed() == []


# --- the runner's gh cannot `pr edit` (2026-12-10) ------------------------------------------------------------------
# Measured on the runner: gh 2.46 with Jr's public_repo token answers every `gh pr edit` with "The 'login' field
# requires one of the following scopes: ['read:org']", while the REST issues labels endpoint works. The expiry's
# label step was `pr edit` only, so it returned "unreadable" on every tick and never closed a tick PR (none ever
# carried jr-timeout; ten sat 126-141 h behind the review cap). The label goes through publish._apply_label, which
# falls back to REST.

SCOPES = ("GraphQL: Your token has not been granted the required scopes to execute this query. The 'login' field "
          "requires one of the following scopes: ['read:org'], but your token has only been granted the: "
          "['public_repo'] scopes.")


def _rest_label(a) -> bool:
    return a[:1] == ("api",) and "POST" in a and any(str(x).endswith("/labels") for x in a)


class RunnerGh(ExpGh):
    """gh 2.46 with Jr's token, as on the runner: `pr edit` fails on read:org, REST labels work."""
    rest_ok = True

    def __call__(self, *a):
        if a[:2] == ("pr", "edit"):
            self.calls.append(a)
            return SimpleNamespace(returncode=1, stdout="", stderr=SCOPES)
        if _rest_label(a):
            self.calls.append(a)
            return SimpleNamespace(returncode=0 if self.rest_ok else 1, stdout="[]", stderr="" if self.rest_ok else "HTTP 502")
        return super().__call__(*a)


def test_an_expiry_labels_through_rest_when_pr_edit_lacks_read_org_as_on_the_runner(tmp_path):
    p = review_tick(1828)
    gh = RunnerGh([p])
    out, _ = expire(gh, {p["headRefName"]: ["E1 no receipt"]})
    assert out["closed"] == [1828] and out["unreadable"] == [] and gh.closed() == [1828]
    rest = [c for c in gh.calls if _rest_label(c)]
    assert len(rest) == 1 and "repos/{owner}/{repo}/issues/1828/labels" in rest[0] and "labels[]=jr-timeout" in rest[0]
    order = [("label",) if _rest_label(c) else c[:2] for c in gh.calls if c[:2] != ("pr", "edit")
             and (_rest_label(c) or c[:2] in (("pr", "comment"), ("pr", "close")))]
    assert order == [("label",), ("pr", "comment"), ("pr", "close")]


def test_an_expiry_whose_label_fails_both_ways_still_closes_nothing(tmp_path):
    p = review_tick(1828)
    gh = RunnerGh([p])
    gh.rest_ok = False
    out, _ = expire(gh, {p["headRefName"]: ["E1 no receipt"]})
    assert out["closed"] == [] and out["unreadable"] == [1828] and gh.closed() == []
    assert not any(c[:2] == ("pr", "comment") for c in gh.calls)


def test_a_close_that_fails_is_never_reported_as_closed(tmp_path):
    """Review BLOCK of #2684 at 67b25b04: `gh pr close` was not checked, so an HTTP 503 on the close left the PR open
    and still counted it as closed. Labelled and marked but open, it is unreadable: the next tick judges it again."""
    p = review_tick(1828)
    gh = RunnerGh([p])
    gh.close_ok = False
    out, _ = expire(gh, {p["headRefName"]: ["E1 no receipt"]})
    assert out["closed"] == [] and out["unreadable"] == [1828]


def test_the_chores_say_which_tick_prs_the_expiry_closed_and_which_it_could_not(tmp_path, monkeypatch):
    p = review_tick(1828)
    monkeypatch.setattr(chores, "_guard", lambda repo, *, base, head, branch: (["E1 no receipt"], []))
    monkeypatch.setattr(chores, "_fetch_branch", lambda branch: None)
    ok = chores.run(RunnerGh([p]), _store(tmp_path), NOW, slug="o/r")
    assert any("tick PR expiry closed #1828" in w for w in ok["warnings"]), ok["warnings"]
    stuck = RunnerGh([p])
    stuck.rest_ok = False
    bad = chores.run(stuck, _store(tmp_path / "b"), NOW, slug="o/r")
    assert any("tick PR expiry could not close #1828" in w and "the close" in w for w in bad["warnings"]), bad["warnings"]


def test_a_heal_give_up_that_leaves_its_pr_open_is_said_in_the_tick_line(tmp_path, monkeypatch):
    """Outside review 2026-12-10: run() dropped _give_up_on_pr's result, and ci_watch then holds the incident for
    its abandon days, so a heal PR whose close failed sat open with nothing said."""
    rec = {"id": "r1", "state": "abandoned", **_abandoned("jr/heal-acdad64deee3", n=2174)}
    monkeypatch.setattr(chores, "plan", lambda gh, slug, prs: [SimpleNamespace(check="pr-fix")])
    monkeypatch.setattr(chores.ci_watch, "is_pr_fix", lambda x: True)
    store = _store(tmp_path)
    monkeypatch.setattr(store, "record", lambda v, now: rec)
    stuck = ExpGh([])
    stuck.close_ok = False
    out = chores.run(stuck, store, NOW, slug="o/r")
    assert any("gave up on #2174" in w and "still open" in w for w in out["warnings"]), out
    fine = _store(tmp_path / "b")
    monkeypatch.setattr(fine, "record", lambda v, now: rec)
    ok = chores.run(ExpGh([]), fine, NOW, slug="o/r")
    assert not any("gave up on" in w for w in ok["warnings"]), ok


def test_backfill_and_build_target_prs_are_never_expired_here_their_owner_is_jr_data_merge(tmp_path):
    prs = [pr(41, branch="jr/tick-20261124-0930-bt", labels=["jr-review", "jr-data"], created=OLD),
           pr(42, branch="jr/tick-20261124-0930-bf", labels=["jr-review", "jr-data"], created=OLD)]
    gh = ExpGh(prs)
    out, fetched = expire(gh, {p["headRefName"]: ["E1 no receipt"] for p in prs})
    assert out == {"closed": [], "kept": [], "unreadable": []} and fetched == [] and gh.calls == []


# --- a heal give-up is a timeout, never an unmarked close (Jr full-autonomy slice 2 PR D, 2026-11-29) ------------
# After ci_watch.MAX_PER_FINGERPRINT failed fixes Jr gives up on its own heal PR and closed it with a plain
# comment: no jr-timeout label, no coordinator marker. Every machine close is now the same shape: the label, then
# the marker with reason=gave-up, then the close, each step checked. A person's PR is only ever commented on.

class GiveUpGh:
    def __init__(self, label_ok=True, comment_ok=True, rest_ok=None, close_ok=True):
        self.calls, self.label_ok, self.comment_ok, self.close_ok = [], label_ok, comment_ok, close_ok
        self.rest_ok = label_ok if rest_ok is None else rest_ok          # a label that fails, fails both ways

    def __call__(self, *a):
        self.calls.append(a)
        if _rest_label(a):
            ok = self.rest_ok
        else:
            ok = {("pr", "edit"): self.label_ok, ("pr", "comment"): self.comment_ok,
                  ("pr", "close"): self.close_ok}.get(a[:2], True)
        return SimpleNamespace(returncode=0 if ok else 1, stdout="", stderr="" if ok else "HTTP 502")


def _abandoned(branch, n=2174):
    return {"context": {"evidence": {"pr": n, "pr_branch": branch}, "kind_detail": "conflict"}}


def test_a_heal_give_up_labels_then_marks_then_closes_and_reads_as_a_coordinator_timeout():
    import pending_prs
    gh = GiveUpGh()
    assert chores._give_up_on_pr(gh, _abandoned("jr/heal-acdad64deee3")) is True
    assert [c[:2] for c in gh.calls] == [("pr", "edit"), ("pr", "comment"), ("pr", "close")]
    assert gh.calls[0] == ("pr", "edit", "2174", "--add-label", "jr-timeout")
    body = gh.calls[1][gh.calls[1].index("--body") + 1]
    assert body.startswith(pending_prs.TIMEOUT_MARKER) and pending_prs.GAVE_UP_REASON in body and "tried this PR" in body
    closed = {"labels": [{"name": "jr-timeout"}], "comments": [{"author": {"login": "espatlas-jr"}, "body": body}]}
    assert pending_prs.coordinator_timeout(closed) and not pending_prs.expired_timeout(closed)


@pytest.mark.parametrize("label_ok, comment_ok", [(False, True), (True, False)])
def test_a_label_or_marker_that_fails_closes_nothing(label_ok, comment_ok):
    gh = GiveUpGh(label_ok=label_ok, comment_ok=comment_ok)
    assert chores._give_up_on_pr(gh, _abandoned("jr/heal-acdad64deee3")) is False
    assert not any(c[:2] == ("pr", "close") for c in gh.calls)


def test_a_heal_give_up_labels_through_rest_when_pr_edit_lacks_read_org_as_on_the_runner():
    gh = GiveUpGh(label_ok=False, rest_ok=True)
    assert chores._give_up_on_pr(gh, _abandoned("jr/heal-acdad64deee3")) is True
    rest = [c for c in gh.calls if _rest_label(c)]
    assert len(rest) == 1 and "repos/{owner}/{repo}/issues/2174/labels" in rest[0] and "labels[]=jr-timeout" in rest[0]
    assert gh.calls[-1][:2] == ("pr", "close")


def test_a_heal_give_up_whose_close_fails_does_not_say_it_closed():
    gh = GiveUpGh(close_ok=False)
    assert chores._give_up_on_pr(gh, _abandoned("jr/heal-acdad64deee3")) is False


def test_a_persons_pr_is_only_commented_on_never_closed():
    gh = GiveUpGh()
    chores._give_up_on_pr(gh, _abandoned("feat/x", n=1822))
    assert [c[:2] for c in gh.calls] == [("pr", "comment")] and "jr-timeout" not in str(gh.calls)


# ops/runner/ (docs/handovers/2026-11-30-jr-runner-job-user): the daily line counts the jobs that run as the unprivileged
# runner user, from the receipts its units leave in a shared, group-readable directory.
def test_the_daily_line_counts_the_jobs_that_ran_as_the_runner_user(tmp_path, monkeypatch):
    import os
    from datetime import datetime, timezone
    now = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
    (tmp_path / "tick.ran").write_text("success 2026-12-03T11:00:05Z\n")
    (tmp_path / "counts.ran").write_text("success 2026-12-01T11:07:05Z\n")
    stale = now.timestamp() - 3 * 3600                                  # counts is hourly: 3 h old is not running
    os.utime(tmp_path / "counts.ran", (stale, stale))
    os.utime(tmp_path / "tick.ran", (now.timestamp() - 600, now.timestamp() - 600))
    (tmp_path / "lab.ran").write_text("running 2026-11-30T10:00:00Z\n")  # the long-running service: started, not stopped
    os.utime(tmp_path / "lab.ran", (stale - 86400 * 3, stale - 86400 * 3))
    monkeypatch.setenv("JR_RUNNER_RECEIPTS", str(tmp_path))
    assert chores.jobs_line(now) == "jobs as jr: 2/14"
    (tmp_path / "lab.ran").write_text("failed stopped 2026-12-03T09:00:00Z\n")
    assert chores.jobs_line(now) == "jobs as jr: 1/14"
    monkeypatch.delenv("JR_RUNNER_RECEIPTS")
    assert chores.jobs_line(now) == "jobs as jr: ?/14"


# --- a stuck PR closes itself (2026-12-13) --------------------------------------------------------------------------
# Measured Dec 13: tick PRs #2768 (`schema` red: a 404 editorial homepage) and #2730 (`ledger-guard` red) passed the
# receipt guard, so the expiry kept them "because the canary merges them"; the canary never merges a PR with a red
# required check, so they held their firmware for good. Heal PRs #2767 and #2773 (doc-only, BLOCKed by the agent review)
# had no timeout at all (jr/kinds.py heal: None) and waited for a person. Both now close as a timeout, never a veto.

class RequiredGh(ExpGh):
    """ExpGh that also answers main's required checks: branch protection's `required` and the rulesets' `ruleset`
    (as measured on main 2026-12-13: ledger-guard, g2-guard and jr-pr-guard only in a ruleset). None: that read fails."""
    def __init__(self, prs, required=("schema", "tests", "jr-tests"), ruleset=("schema", "ledger-guard", "g2-guard"),
                 protection=404, **kw):
        super().__init__(prs, **kw)
        self.required, self.ruleset, self.protection = required, ruleset, protection

    def __call__(self, *a):
        if a[:2] == ("api", "repos/o/r/branches/main/protection/required_status_checks"):
            self.calls.append(a)
            if isinstance(self.protection, int):
                return SimpleNamespace(returncode=1, stdout="", stderr=f"gh: Not Found (HTTP {self.protection})")
            return SimpleNamespace(returncode=0, stdout=json.dumps(
                {"contexts": list(self.protection), "checks": [{"context": c, "app_id": a} for c, a in self.protection.items()]}),
                stderr="")
        if a[:2] == ("api", "repos/o/r/branches/main"):
            self.calls.append(a)
            if self.required is None:
                return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
            rsc = {"contexts": list(self.required)}
            if isinstance(self.required, dict):
                rsc["checks"] = [{"context": c, "app_id": a} for c, a in self.required.items()]
            return SimpleNamespace(returncode=0, stdout=json.dumps({"protection": {"required_status_checks": rsc}}),
                                   stderr="")
        if a[:1] == ("api",) and str(a[1]).startswith("repos/o/r/rules/branches/main"):
            self.calls.append(a)
            if self.ruleset is None:
                return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
            rows = ([{"context": c, "integration_id": a} for c, a in self.ruleset.items()]
                    if isinstance(self.ruleset, dict) else [{"context": c} for c in self.ruleset])
            pages = [[{"type": "deletion"}, {"type": "required_status_checks", "parameters": {
                         "required_status_checks": rows[:1]}}],
                     [{"type": "required_status_checks", "parameters": {"required_status_checks": rows[1:]}}]]
            rules = pages[0] + pages[1] if "--paginate" in a else pages[0]
            return SimpleNamespace(returncode=0, stdout=json.dumps(rules), stderr="")
        return super().__call__(*a)


def red_tick(n, checks, created=OLD):
    return {**review_tick(n, created=created), "statusCheckRollup": checks}


def expire_red(gh, verdicts, now=NOW, dry_run=False):
    fetched = []

    def guard(repo, *, base, head, branch):
        got = verdicts.get(branch, [])
        if isinstance(got, Exception):
            raise got
        return got, []
    out = chores.expire_tick_prs(gh, gh.prs, now, dry_run, guard=guard, fetch=lambda b: fetched.append(b), slug="o/r")
    return out, fetched


def test_a_tick_pr_the_guard_vouches_for_but_red_on_a_required_check_closes_as_a_timeout(tmp_path):
    import pending_prs
    p = red_tick(2768, [check("tests"), check("schema", conclusion="FAILURE", run=77, job=78)])
    gh = RequiredGh([p])
    out, fetched = expire_red(gh, {})                      # the guard vouches: no problem
    assert out == {"closed": [2768], "kept": [], "unreadable": []} and gh.closed() == [2768]
    assert fetched == []                                   # a red required check is a fact GitHub reported: no fetch, no guard
    order = [c[:2] for c in gh.calls if c[:2] in (("pr", "edit"), ("pr", "comment"), ("pr", "close"))]
    assert order == [("pr", "edit"), ("pr", "comment"), ("pr", "close")]
    text = next(c for c in gh.calls if c[:2] == ("pr", "comment"))[-1]
    assert "`schema`" in text and "72 h" in text and "7 days" in text and "timeout" in text
    replay = _replayed(gh, 2768)
    assert pending_prs.coordinator_timeout(replay) and pending_prs.expired_timeout(replay)


def test_a_check_only_a_ruleset_requires_is_required_too(tmp_path):
    """#2730, measured 2026-12-13: `ledger-guard` red, required by a ruleset and absent from branch protection's list."""
    p = red_tick(2730, [check("schema"), check("ledger-guard", conclusion="FAILURE", run=55, job=56)])
    gh = RequiredGh([p])
    out, fetched = expire_red(gh, {})
    assert out["closed"] == [2730] and gh.closed() == [2730] and fetched == []
    assert "`ledger-guard`" in next(c for c in gh.calls if c[:2] == ("pr", "comment"))[-1]


@pytest.mark.parametrize("broken", ["required", "ruleset"])
def test_either_required_list_unreadable_is_no_list(tmp_path, broken):
    p = red_tick(2730, [check("ledger-guard", conclusion="FAILURE")])
    gh = RequiredGh([p], **{broken: None})
    out, _ = expire_red(gh, {})
    assert out == {"closed": [], "kept": [], "unreadable": [2730]} and gh.closed() == []


def test_a_red_check_that_is_not_required_or_not_a_failure_keeps_an_eligible_tick_pr(tmp_path):
    p = red_tick(2730, [check("sources-live", conclusion="FAILURE"), check("tests", conclusion="CANCELLED"),
                        check("schema")])
    gh = RequiredGh([p])
    out, fetched = expire_red(gh, {})
    assert out == {"closed": [], "kept": [2730], "unreadable": []} and gh.closed() == [] and fetched == [p["headRefName"]]


def test_unreadable_required_checks_never_keep_or_close_a_vouched_tick_pr_on_a_guess(tmp_path):
    vouched = red_tick(1, [check("schema", conclusion="FAILURE")], created="2026-11-11T10:00:00Z")
    failing = red_tick(2, [check("schema", conclusion="FAILURE")], created="2026-11-12T10:00:00Z")
    gh = RequiredGh([vouched, failing], required=None)
    out, _ = expire_red(gh, {failing["headRefName"]: ["E1 no receipt"]})
    # the guard's own reasons still close #2 (a readable verdict); #1 has a failure nobody can place
    assert out == {"closed": [2], "kept": [], "unreadable": [1]} and gh.closed() == [2]
    assert sum(1 for c in gh.calls if c[:2] == ("api", "repos/o/r/branches/main")) == 1     # read once a tick


def test_a_green_vouched_tick_pr_never_reads_the_required_checks(tmp_path):
    p = red_tick(5, [check("schema"), check("tests")])
    gh = RequiredGh([p])
    out, _ = expire_red(gh, {})
    assert out["kept"] == [5] and not any(c[:2] == ("api", "repos/o/r/branches/main") for c in gh.calls)


def pass_(head=H1):
    v = {"verdict": "PASS", "head": head, "findings": [], "checked": ["pytest"]}
    return {"user": {"login": "espatlas-jr"}, "body": ar.render_comment(v, "subscription")}


HEAL_OLD, HEAL_YOUNG = "2026-11-17T12:00:00Z", "2026-11-17T13:00:00Z"   # 48 h 05 min and 47 h 05 min before NOW


def heal_pr(n, created=HEAL_OLD, head=H1, **kw):
    return pr(n, branch=f"jr/heal-a545548f{n:04d}", head=head, labels=["needs-human"], created=created, **kw)


def heal_expire(gh, now=NOW, dry_run=False):
    return chores.expire_heal_prs(gh, "o/r", gh.prs, now, dry_run)


def test_a_heal_pr_blocked_at_its_head_closes_as_a_timeout_after_48_h(tmp_path):
    import pending_prs
    p = heal_pr(2767)
    gh = ExpGh([p], comments={2767: [block(H1)]})
    out = heal_expire(gh)
    assert out == {"closed": [2767], "kept": [], "unreadable": []} and gh.closed() == [2767]
    order = [c[:2] for c in gh.calls if c[:2] in (("pr", "edit"), ("pr", "comment"), ("pr", "close"))]
    assert order == [("pr", "edit"), ("pr", "comment"), ("pr", "close")]
    assert ("pr", "edit", "2767", "--add-label", "jr-timeout") in gh.calls
    body = next(c for c in gh.calls if c[:2] == ("pr", "comment"))[-1]
    assert body.startswith(pending_prs.TIMEOUT_MARKER) and pending_prs.EXPIRED_REASON in body
    assert "timeout" in body and "48 h" in body and "BLOCK" in body
    assert pending_prs.coordinator_timeout(_replayed(gh, 2767))


def test_a_heal_pr_with_no_verdict_at_its_current_head_waits_for_the_review(tmp_path):
    """Coordinator, 2026-12-13: a code fix pushed late must never close unreviewed (and with one live record per
    fingerprint no new heal would be dispatched). Only a trusted BLOCK at the CURRENT head closes; no verdict there
    (a review-fix push not judged yet, or the review lane down) waits."""
    none = heal_pr(1, created="2026-11-16T10:00:00Z")
    pushed = heal_pr(2, created="2026-11-16T11:00:00Z")                # BLOCK for the older head H2, none for H1 yet
    passed_before = heal_pr(3)                                          # PASS for the older head, none for H1
    gh = ExpGh([none, pushed, passed_before], comments={2: [block(H2)], 3: [pass_(H2)]})
    assert heal_expire(gh) == {"closed": [], "kept": [1, 2, 3], "unreadable": []} and gh.closed() == []
    assert not any(c[:2] in (("pr", "edit"), ("pr", "comment")) for c in gh.calls)


def test_a_pass_at_the_current_head_is_left_for_the_code_canary_and_the_newest_verdict_counts(tmp_path):
    passed, reblocked = heal_pr(1, created="2026-11-16T10:00:00Z"), heal_pr(2)
    gh = ExpGh([passed, reblocked], comments={1: [block(H1), pass_(H1)], 2: [pass_(H1), block(H1)]})
    assert heal_expire(gh) == {"closed": [2], "kept": [1], "unreadable": []} and gh.closed() == [2]


def test_a_block_from_an_untrusted_account_closes_nothing(tmp_path):
    forged = {**block(H1), "user": {"login": "someone"}}
    gh = ExpGh([heal_pr(3)], comments={3: [forged]})
    assert heal_expire(gh) == {"closed": [], "kept": [3], "unreadable": []} and gh.closed() == []


def test_only_old_ready_heal_prs_of_this_repo_on_main_are_ever_looked_at(tmp_path):
    prs = [heal_pr(1, created=HEAL_YOUNG), heal_pr(2, draft=True), heal_pr(3, fork=True), heal_pr(4, base="feat/x"),
           pr(5, branch="jr/tick-20261116-0700", labels=["jr-review"], created=OLD),
           pr(6, branch="feat/x", labels=["needs-human"], created=OLD),
           pr(7, branch="jr/research-resolver-0cc6631792bcf99e9934f54b", created=OLD)]
    gh = ExpGh(prs, comments={n: [block(H1)] for n in range(1, 8)})
    assert heal_expire(gh) == {"closed": [], "kept": [], "unreadable": []} and gh.calls == []


class NoCommentsGh(ExpGh):
    def __call__(self, *a):
        if a[:1] == ("api",) and "/comments" in str(a[1]):
            self.calls.append(a)
            return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
        return super().__call__(*a)


def test_unreadable_comments_never_close_a_heal_pr(tmp_path):
    gh = NoCommentsGh([heal_pr(2773)])
    assert heal_expire(gh) == {"closed": [], "kept": [], "unreadable": [2773]} and gh.closed() == []


@pytest.mark.parametrize("step", ["label_ok", "comment_ok", "close_ok"])
def test_a_heal_expiry_step_that_fails_is_never_reported_as_closed(tmp_path, step):
    gh = ExpGh([heal_pr(2767)], comments={2767: [block(H1)]})
    setattr(gh, step, False)
    out = heal_expire(gh)
    assert out["closed"] == [] and out["unreadable"] == [2767]
    if step != "close_ok":
        assert gh.closed() == []                               # no label or no marker: no close (it would read as a veto)


def test_at_most_two_heal_prs_a_tick_oldest_first_and_a_dry_run_closes_nothing(tmp_path):
    prs = [heal_pr(30, created="2026-11-15T10:00:00Z"), heal_pr(10, created="2026-11-13T10:00:00Z"),
           heal_pr(20, created="2026-11-14T10:00:00Z")]
    blocks = {n: [block(H1)] for n in (10, 20, 30)}
    assert heal_expire(ExpGh(prs, comments=blocks))["closed"] == [10, 20]
    dry = ExpGh(prs, comments=blocks)
    assert heal_expire(dry, dry_run=True)["closed"] == [10, 20] and dry.closed() == []
    assert not any(c[:2] in (("pr", "edit"), ("pr", "comment")) for c in dry.calls)


def test_both_expiries_close_through_the_one_timeout_helper(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(chores, "_timeout_close", lambda gh, n, head, reason, text, dry_run=False, **kw:
                        seen.append((n, head, reason, dry_run)) or "closed")
    import pending_prs
    expire_red(RequiredGh([red_tick(2768, [check("schema", conclusion="FAILURE")])]), {})
    heal_expire(ExpGh([heal_pr(2767)], comments={2767: [block(H1)]}), dry_run=True)
    # each passes the LISTED head: the one its red check or BLOCK was read at, re-checked before and after the label
    assert seen == [(2768, H1, pending_prs.EXPIRED_REASON, False), (2767, H1, pending_prs.EXPIRED_REASON, True)]


def test_the_chores_run_both_expiries_with_mains_required_checks_and_report_them(tmp_path, monkeypatch):
    quiet = {"reruns": [], "verdicts": [], "fingerprints": set(), "update_branch": []}
    monkeypatch.setattr(chores, "red_prs", lambda *a, **k: quiet)     # red_prs already reran and refreshed these
    prs = [red_tick(2768, [check("schema", conclusion="FAILURE")]), heal_pr(2767)]
    gh = RequiredGh(prs, comments={2767: [block(H1)]})
    out = chores.run(gh, _store(tmp_path), NOW, slug="o/r")
    assert out["status"] == "ok", out
    assert out["expired"] == [2768] and out["heal_expired"] == [2767] and gh.closed() == [2768, 2767]
    assert any("heal PR expiry closed #2767" in w for w in out["warnings"]), out["warnings"]
    dry = chores.run(RequiredGh(prs, comments={2767: [block(H1)]}), _store(tmp_path / "d"), NOW, slug="o/r", dry_run=True)
    assert "close tick PR #2768 (72 h, not eligible)" in dry["would"]
    assert any(w.startswith("close heal PR #2767 (48 h") for w in dry["would"]), dry["would"]


# --- review BLOCK of #2783 (2026-12-13) -----------------------------------------------------------------------------

def test_a_heal_pr_whose_head_moved_or_that_closed_since_the_listing_is_never_closed(tmp_path):
    """The BLOCK belongs to the listed head: a fix pushed between the listing and the close is a new head nobody has
    judged. The PR is read again right before the close; a moved head or a PR no longer open waits."""
    moved, gone = heal_pr(1, created="2026-11-16T10:00:00Z"), heal_pr(2)
    gh = ExpGh([moved, gone], comments={1: [block(H1)], 2: [block(H1)]}, states={2: "CLOSED"})
    gh.heads = {1: H2}
    assert heal_expire(gh) == {"closed": [], "kept": [1, 2], "unreadable": []} and gh.closed() == []
    assert ("pr", "view", "1", "--json", "headRefOid,state,isDraft,baseRefName") in gh.calls
    assert not any(c[:2] in (("pr", "edit"), ("pr", "comment")) for c in gh.calls)


def test_the_heal_pr_is_read_again_right_before_its_close_and_an_unreadable_read_closes_nothing(tmp_path):
    gh = ExpGh([heal_pr(2767)], comments={2767: [block(H1)]})
    assert heal_expire(gh)["closed"] == [2767]
    acts = [c[:2] for c in gh.calls if c[:2] in (("pr", "view"), ("pr", "edit"), ("pr", "comment"), ("pr", "close"))]
    assert acts == [("pr", "view"), ("pr", "edit"), ("pr", "comment"), ("pr", "view"), ("pr", "close")]
    broken = ExpGh([heal_pr(2767)], comments={2767: [block(H1)]})
    broken.view_ok = False
    assert heal_expire(broken) == {"closed": [], "kept": [], "unreadable": [2767]} and broken.closed() == []


def status(context, state):
    """A commit status in statusCheckRollup (a StatusContext): `context` and `state`, no name, no conclusion."""
    return {"__typename": "StatusContext", "context": context, "state": state, "targetUrl": "https://ci.example/x"}


@pytest.mark.parametrize("state", ["FAILURE", "ERROR", "failure"])
def test_a_required_commit_status_that_failed_closes_the_tick_pr_too(tmp_path, state):
    p = red_tick(2730, [check("schema"), status("ledger-guard", state)])
    gh = RequiredGh([p])
    out, fetched = expire_red(gh, {})
    assert out["closed"] == [2730] and fetched == []
    assert "`ledger-guard`" in next(c for c in gh.calls if c[:2] == ("pr", "comment"))[-1]


def test_a_status_that_is_not_required_or_not_failed_keeps_a_vouched_tick_pr(tmp_path):
    p = red_tick(2730, [check("schema"), status("ledger-guard", "PENDING"), status("vercel", "ERROR")])
    out, _ = expire_red(RequiredGh([p]), {})
    assert out == {"closed": [], "kept": [2730], "unreadable": []}


def test_red_prs_and_the_canary_retry_still_read_check_runs_only():
    """_red_required's callers (red_prs, canary_retry) are unchanged: a commit status is never a rerun or a heal job."""
    p = red_tick(2730, [status("ledger-guard", "ERROR")])
    assert chores._red_required(p, ["ledger-guard"]) == []


def test_the_rulesets_are_read_whole_across_pages(tmp_path):
    p = red_tick(2730, [check("schema"), check("g2-guard", conclusion="FAILURE")])      # g2-guard: page 2 only
    gh = RequiredGh([p])
    assert expire_red(gh, {})[0]["closed"] == [2730]
    assert ("api", "repos/o/r/rules/branches/main?per_page=100", "--paginate") in gh.calls


def test_the_two_caps_are_separate_two_tick_closes_and_two_heal_closes_a_tick(tmp_path, monkeypatch):
    quiet = {"reruns": [], "verdicts": [], "fingerprints": set(), "update_branch": []}
    monkeypatch.setattr(chores, "red_prs", lambda *a, **k: quiet)
    ticks = [red_tick(n, [check("schema", conclusion="FAILURE")], created=f"2026-11-1{n}T10:00:00Z") for n in (1, 2, 3)]
    heals = [heal_pr(n, created=f"2026-11-1{n - 10}T10:00:00Z") for n in (11, 12, 13)]
    gh = RequiredGh(ticks + heals, comments={n: [block(H1)] for n in (11, 12, 13)})
    out = chores.run(gh, _store(tmp_path), NOW, slug="o/r")
    assert out["expired"] == [1, 2] and out["heal_expired"] == [11, 12], out
    assert chores.EXPIRE_PER_TICK == 2


# --- second review BLOCK of #2783 (2026-12-13): the close is re-checked around the label and marker; app pins ------

ACTS = (("pr", "view"), ("pr", "edit"), ("pr", "comment"), ("pr", "close"))


def _acts(gh):
    return [c[:2] if "--remove-label" not in c else ("pr", "unlabel") for c in gh.calls
            if c[:2] in ACTS or (c[:2] == ("api", "--method") and "DELETE" in c)]


def _one(kind, n=7, **kw):
    """One PR of `kind` that its expiry closes: a tick PR red on a required Actions run, or a heal PR BLOCKed at H1."""
    if kind == "tick":
        gh = RequiredGh([red_tick(n, [check("schema", conclusion="FAILURE", run=77, job=78)])], **kw)
        return gh, lambda dry_run=False: expire_red(gh, {}, dry_run=dry_run)[0]
    gh = ExpGh([heal_pr(n)], comments={n: [block(H1)]}, **kw)
    return gh, lambda dry_run=False: heal_expire(gh, dry_run=dry_run)


@pytest.mark.parametrize("kind", ["tick", "heal"])
def test_a_pr_is_read_again_before_its_label_and_after_its_marker_right_before_the_close(tmp_path, kind):
    gh, run = _one(kind)
    assert run()["closed"] == [7]
    assert _acts(gh) == [("pr", "view"), ("pr", "edit"), ("pr", "comment"), ("pr", "view"), ("pr", "close")]
    first = "headRefOid,state,isDraft,baseRefName" + (",labels" if kind == "tick" else "")    # a tick PR: its label too
    assert ("pr", "view", "7", "--json", first) in gh.calls


@pytest.mark.parametrize("kind", ["tick", "heal"])
@pytest.mark.parametrize("change",[{"headRefOid": H2}, {"state": "CLOSED"}, {"state": "MERGED"}, {"isDraft": True},
                                    {"baseRefName": "release"}])
def test_a_pr_that_changed_since_the_listing_is_kept_and_nothing_is_posted(tmp_path, kind, change):
    """The red check and the BLOCK were read at the listed head of an open, ready PR based on main: a moved head (a
    push nobody judged), a PR no longer open, a draft or another base is not that PR any more."""
    gh, run = _one(kind)
    gh.view_seq = {7: [change]}
    assert run() == {"closed": [], "kept": [7], "unreadable": []}
    assert _acts(gh) == [("pr", "view")]


@pytest.mark.parametrize("kind", ["tick", "heal"])
def test_a_re_read_that_fails_before_the_label_is_unreadable_and_posts_nothing(tmp_path, kind):
    gh, run = _one(kind)
    gh.view_seq = {7: ["fail"]}
    assert run() == {"closed": [], "kept": [], "unreadable": [7]} and _acts(gh) == [("pr", "view")]


@pytest.mark.parametrize("kind", ["tick", "heal"])
def test_a_head_that_moves_after_the_marker_is_not_closed_and_the_label_comes_off(tmp_path, kind):
    """D: GitHub's close cannot be made conditional on a head, so the last read is after the label and the marker.
    A push landing between the first read and that one is not closed. While the PR is open the label and marker hold
    and veto nothing (jr/pending_prs.py reads coordinator_timeout on closed PRs only); left on, a person's later close
    would read as Jr's timeout (a 7-day cooldown instead of a veto), so the label comes off and the marker stays."""
    import pending_prs
    gh, run = _one(kind)
    gh.view_seq = {7: [{}, {"headRefOid": H2}]}
    assert run() == {"closed": [], "kept": [7], "unreadable": []}
    assert _acts(gh) == [("pr", "view"), ("pr", "edit"), ("pr", "comment"), ("pr", "view"), ("pr", "unlabel")]
    assert ("pr", "edit", "7", "--remove-label", "jr-timeout") in gh.calls
    later = _replayed(gh, 7)                    # a person closes it afterwards: their close is a veto, not a timeout
    assert not pending_prs.coordinator_timeout(later) and not pending_prs.expired_timeout(later)


@pytest.mark.parametrize("kind", ["tick", "heal"])
@pytest.mark.parametrize("last", ["fail", {"state": "CLOSED"}])
def test_a_label_that_will_not_come_off_or_a_last_read_that_fails_is_unreadable(tmp_path, kind, last):
    gh, run = _one(kind)
    gh.view_seq = {7: [{}, last]}
    gh.unlabel_ok = last == "fail"
    out = run()
    assert out == {"closed": [], "kept": [], "unreadable": [7]} and gh.closed() == []
    assert ("pr", "unlabel") in _acts(gh)       # the label is always asked off when the PR is not closed


def test_an_open_pr_with_the_label_and_marker_holds_exactly_what_it_holds_without_them():
    """What a stuck label and marker mean while the PR is open: nothing. pending_prs.build holds an open tick PR's
    firmware as OPEN whatever its labels and comments; coordinator_timeout matters only once the PR is closed."""
    import pending_prs
    from datetime import datetime, timezone
    bare = {**review_tick(9), "files": [{"path": "data/recipes/esp32-s3-devkitc-1__frothfet-firmware/recipe.md"}]}
    marked = {**bare, "labels": bare["labels"] + [{"name": "jr-timeout"}],
              "comments": [{"author": {"login": "espatlas-jr"},
                            "body": f"{pending_prs.TIMEOUT_MARKER}\n{pending_prs.EXPIRED_REASON}\nJr closes this"}]}
    now = datetime(2026, 11, 19, 12, 5, tzinfo=timezone.utc)
    a, b = pending_prs.build([bare], [], now), pending_prs.build([marked], [], now)
    assert {k: h.state for k, h in a.holds.items()} == {k: h.state for k, h in b.holds.items()} == {"frothfet-firmware": "open"}


@pytest.mark.parametrize("kind", ["tick", "heal"])
def test_a_dry_run_reads_the_pr_once_and_posts_nothing(tmp_path, kind):
    gh, run = _one(kind)
    assert run(dry_run=True)["closed"] == [7] and _acts(gh) == [("pr", "view")]
    gh2, run2 = _one(kind)
    gh2.view_seq = {7: [{"headRefOid": H2}]}
    assert run2(dry_run=True) == {"closed": [], "kept": [7], "unreadable": []}


def test_main_required_reads_each_checks_app_pin_from_both_sources():
    gh = RequiredGh([], required={"schema": 15368, "tests": 15368}, ruleset={"ledger-guard": 15368, "g2-guard": None})
    assert chores._main_required(gh, "o/r") == {"schema": 15368, "tests": 15368, "ledger-guard": 15368, "g2-guard": None}
    gh = RequiredGh([], required=("schema", "tests"), ruleset=("ledger-guard",))      # no pins anywhere: unpinned
    assert chores._main_required(gh, "o/r") == {"schema": None, "tests": None, "ledger-guard": None}
    # a check two rules name: a red check that breaks either rule blocks the merge, so the looser pin wins
    gh = RequiredGh([], required={"schema": 99, "tests": 99, "quotes": -1}, ruleset={"schema": None, "tests": 15368})
    assert chores._main_required(gh, "o/r") == {"schema": None, "tests": 15368, "quotes": None}


def non_actions(name, conclusion="FAILURE"):
    """A check run another app made: its detailsUrl is no Actions job and it belongs to no workflow."""
    return {"__typename": "CheckRun", "name": name, "status": "COMPLETED", "conclusion": conclusion,
            "detailsUrl": "https://ci.example/builds/7"}


@pytest.mark.parametrize("red", [
    status("schema", "FAILURE"),                                        # a status can never satisfy a pinned rule
    status("schema", "ERROR"),
    non_actions("schema"),                                              # another app's check run
    {**check("schema", conclusion="FAILURE"), "workflowName": ""},      # an Actions-looking url with no workflow
])
def test_a_red_check_beside_an_actions_pinned_requirement_is_not_the_required_one_and_closes_nothing(tmp_path, red):
    p = red_tick(2768, [check("tests"), red])
    gh = RequiredGh([p], required={"schema": 15368, "tests": 15368}, ruleset={})
    out, fetched = expire_red(gh, {})
    assert out == {"closed": [], "kept": [2768], "unreadable": []} and gh.closed() == [] and fetched


def test_an_actions_run_red_on_an_actions_pinned_requirement_closes(tmp_path):
    p = red_tick(2768, [check("tests"), check("schema", conclusion="FAILURE", run=77, job=78)])
    gh = RequiredGh([p], required={"schema": 15368, "tests": 15368}, ruleset={})
    out, fetched = expire_red(gh, {})
    assert out["closed"] == [2768] and fetched == []
    assert "(run 77)" in next(c for c in gh.calls if c[:2] == ("pr", "comment"))[-1]


@pytest.mark.parametrize("red", [check("schema", conclusion="FAILURE"), status("schema", "FAILURE"), non_actions("schema")])
def test_a_check_pinned_to_another_app_never_counts_we_cannot_prove_who_made_it(tmp_path, red):
    gh = RequiredGh([red_tick(2768, [red])], required={"schema": 4242}, ruleset={})
    assert expire_red(gh, {})[0] == {"closed": [], "kept": [2768], "unreadable": []}


@pytest.mark.parametrize("red", [check("schema", conclusion="FAILURE"), status("schema", "FAILURE"), non_actions("schema")])
def test_an_unpinned_requirement_counts_any_red_check_run_or_status_by_that_name(tmp_path, red):
    gh = RequiredGh([red_tick(2768, [red])], required={"schema": None}, ruleset={})
    assert expire_red(gh, {})[0]["closed"] == [2768]


# --- third review BLOCK of #2783 (2026-12-13): the last read re-checks the reason, the label, a failed close --------

def test_a_red_check_that_went_green_by_the_last_read_is_not_closed_and_the_label_comes_off(tmp_path):
    gh, run = _one("tick")
    gh.view_seq = {7: [{}, {"statusCheckRollup": [check("schema"), check("tests")]}]}
    assert run() == {"closed": [], "kept": [7], "unreadable": []} and gh.closed() == []
    assert ("pr", "unlabel") in _acts(gh)
    last = [c for c in gh.calls if c[:2] == ("pr", "view")][-1]
    assert "statusCheckRollup" in last[last.index("--json") + 1]


def test_another_required_check_red_at_the_last_read_is_not_the_reason_and_closes_nothing(tmp_path):
    gh, run = _one("tick")
    gh.view_seq = {7: [{}, {"statusCheckRollup": [check("schema"), check("tests", conclusion="FAILURE")]}]}
    assert run()["kept"] == [7] and gh.closed() == []


def test_the_same_red_check_at_the_last_read_closes(tmp_path):
    gh, run = _one("tick")
    gh.view_seq = {7: [{}, {"statusCheckRollup": [check("schema", conclusion="FAILURE", run=78, job=79)]}]}
    assert run()["closed"] == [7]


def test_a_guard_close_stands_whatever_the_last_read_shows_of_the_checks(tmp_path):
    p = review_tick(1828)
    gh = ExpGh([p])
    gh.view_seq = {1828: [{}, {"statusCheckRollup": [check("schema")]}]}
    out, _ = expire(gh, {p["headRefName"]: ["E1 no receipt"]})
    assert out["closed"] == [1828]


def test_a_heal_pr_with_a_newer_pass_at_its_head_by_the_last_read_is_not_closed(tmp_path):
    gh = ExpGh([heal_pr(7)], comments={7: [block(H1)]})
    gh.comments_seq = {7: [[block(H1)], [block(H1), pass_(H1)]]}
    assert heal_expire(gh) == {"closed": [], "kept": [7], "unreadable": []} and gh.closed() == []
    assert ("pr", "unlabel") in _acts(gh)
    assert sum(1 for c in gh.calls if c[:1] == ("api",) and str(c[1]).endswith("/7/comments")) == 2


def test_heal_comments_that_cannot_be_read_at_the_last_read_close_nothing(tmp_path):
    gh = ExpGh([heal_pr(7)], comments={7: [block(H1)]})
    gh.comments_seq = {7: [[block(H1)], "fail"]}
    assert heal_expire(gh) == {"closed": [], "kept": [], "unreadable": [7]} and gh.closed() == []


@pytest.mark.parametrize("kind", ["tick", "heal"])
def test_a_close_that_fails_on_a_pr_still_open_takes_the_label_off_and_is_unreadable(tmp_path, kind):
    import pending_prs
    gh, run = _one(kind)
    gh.close_ok = False
    assert run() == {"closed": [], "kept": [], "unreadable": [7]}
    assert _acts(gh)[-2:] == [("pr", "view"), ("pr", "unlabel")]
    assert not pending_prs.coordinator_timeout(_replayed(gh, 7))       # a person's later close stays a veto


@pytest.mark.parametrize("kind", ["tick", "heal"])
def test_a_close_that_errs_but_closed_the_pr_is_closed(tmp_path, kind):
    gh, run = _one(kind)
    gh.close_ok = False
    gh.view_seq = {7: [{}, {}, {"state": "CLOSED"}]}
    assert run()["closed"] == [7] and ("pr", "unlabel") not in _acts(gh)


@pytest.mark.parametrize("when", [0, 1])
def test_a_tick_pr_that_lost_its_review_label_is_kept(tmp_path, when):
    gh, run = _one("tick")
    seq = [{}, {}]
    seq[when] = {"labels": []}
    gh.view_seq = {7: seq}
    assert run() == {"closed": [], "kept": [7], "unreadable": []} and gh.closed() == []
    assert _acts(gh) == ([("pr", "view")] if when == 0 else
                         [("pr", "view"), ("pr", "edit"), ("pr", "comment"), ("pr", "view"), ("pr", "unlabel")])
    first = next(c for c in gh.calls if c[:2] == ("pr", "view"))
    assert "labels" in first[first.index("--json") + 1]


@pytest.mark.parametrize("protection,want", [
    ({"schema": 15368, "tests": 15368, "jr-tests": 15368}, {"schema": 15368, "tests": 15368, "jr-tests": 15368}),
    (404, {"schema": None, "tests": None, "jr-tests": None}),
    (403, {"schema": None, "tests": None, "jr-tests": None}),
    (502, None),
])
def test_contexts_without_checks_take_their_pins_from_the_protection_endpoint(protection, want):
    """The branch summary gives contexts and no app ids: the protection endpoint has them. Without admin rights it
    answers 404 or 403 and the contexts stay unpinned; any other failure is no list."""
    gh = RequiredGh([], required=("schema", "tests", "jr-tests"), ruleset={}, protection=protection)
    assert chores._main_required(gh, "o/r") == want
    assert ("api", "repos/o/r/branches/main/protection/required_status_checks") in gh.calls


def test_a_summary_with_app_ids_needs_no_protection_read():
    gh = RequiredGh([], required={"schema": 15368}, ruleset={}, protection=502)
    assert chores._main_required(gh, "o/r") == {"schema": 15368}
    assert not any(c[:2] == ("api", "repos/o/r/branches/main/protection/required_status_checks") for c in gh.calls)


def test_an_empty_classic_list_that_was_read_gives_the_ruleset_pins(tmp_path):
    gh = RequiredGh([], required=(), ruleset={"ledger-guard": 15368})
    assert chores._main_required(gh, "o/r") == {"ledger-guard": 15368}
    p = red_tick(2730, [check("schema"), check("ledger-guard", conclusion="FAILURE", run=55, job=56)])
    out, _ = expire_red(RequiredGh([p], required=(), ruleset={"ledger-guard": 15368}), {})
    assert out["closed"] == [2730]
    assert chores._main_required(RequiredGh([], required=None, ruleset={"ledger-guard": 15368}), "o/r") is None


# --- a BLOCKed heal PR is Jr's queue, not a wait on a person (2026-12-14) ------------------------------------------
# Measured [REAL] on the runner's heal-incidents.json: the Dec 14 row read ok False, waiting 1, stuck 0, grew +3,
# by_person 0. The one wait was the needs-human label on heal PR #2767, BLOCKed at its head: Jr's review-fix ran twice
# and gave up, and expire_heal_prs closes it 48 h after it was opened. No person is in that path. The label stays
# (plan() opens review-fix on needs-human plus a BLOCK at the head); the daily line shows the PR in Jr's queue.
HEAL_YOUNG_DAY = "2026-11-18T12:00:00Z"          # 24 h before the day-19 digest: younger than the heal expiry


def _labelled(n, branch=None, **kw):
    return pr(n, branch=branch or f"jr/heal-a545548f{n:04d}", labels=["needs-human"], created=HEAL_YOUNG_DAY, **kw)


def test_a_heal_pr_blocked_at_its_head_does_not_break_the_day_and_is_in_jrs_queue(tmp_path):
    store = _store(tmp_path)
    gh = Gh([_labelled(2767)], comments={2767: [block(H1)]}, merged=merged_jr("espatlas-jr"))
    line = _day(store, gh, 19)
    assert "self-sufficient 1/7 days" in line and "nothing of Jr's waits on a person" in line, line
    assert "Jr's own queue: 1 open" in line and "#2767 BLOCK (Jr closes it at 48 h)" in line, line
    assert store._load()["scoreboard"][-1]["waiting"] == 0


@pytest.mark.parametrize("comments", [[pass_(H1)], [block(H1), pass_(H1)], [block(H2)], []])
def test_a_heal_pr_with_a_pass_no_verdict_or_a_block_of_another_head_still_breaks_the_day(tmp_path, comments):
    """A PASS with needs-human is a human-only path (no machine merges it): a person is in the loop. No verdict at the
    head, or a BLOCK of an older head only, is not the expiry's case either."""
    gh = Gh([_labelled(2767)], comments={2767: comments}, merged=merged_jr("espatlas-jr"))
    line = _day(_store(tmp_path), gh, 19)
    assert "self-sufficient 0/7 days" in line and "#2767 needs-human" in line, line


@pytest.mark.parametrize("branch", ["jr/tick-20261118-0700", "jr/research-pam-63e3"])
def test_a_tick_or_research_pr_with_the_label_still_breaks_the_day_whatever_its_verdict(tmp_path, branch):
    gh = Gh([_labelled(31, branch=branch)], comments={31: [block(H1)]}, merged=merged_jr("espatlas-jr"))
    line = _day(_store(tmp_path), gh, 19)
    assert "self-sufficient 0/7 days" in line and "#31 needs-human" in line, line


def test_an_unreadable_comment_read_still_breaks_the_day(tmp_path):
    gh = NoCommentsGh([_labelled(2767)], merged=merged_jr("espatlas-jr"))
    line = _day(_store(tmp_path), gh, 19)
    assert "self-sufficient 0/7 days" in line and "#2767 needs-human" in line, line
    assert any(c[:1] == ("api",) and str(c[1]).endswith("/2767/comments") for c in gh.calls)


@pytest.mark.parametrize("kw", [{"draft": True}, {"fork": True}, {"base": "release"}])
def test_a_blocked_heal_pr_the_expiry_never_closes_still_breaks_the_day(tmp_path, kw):
    """Only a heal PR expire_heal_prs would close (ready, same repository, based on main) is Jr's to finish."""
    gh = Gh([_labelled(2767, **kw)], comments={2767: [block(H1)]}, merged=merged_jr("espatlas-jr"))
    assert "self-sufficient 0/7 days" in _day(_store(tmp_path), gh, 19)
