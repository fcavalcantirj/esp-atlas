"""scripts/data_merge.py — the one serialized merger of Jr's data PRs (Jr redesign plan, step 6). Pure decisions over
fake PR states; no network, no git."""
import json

import pytest

import data_merge as dm
import kinds

NOW = "2026-11-22T18:00:00Z"
ON = {"autonomy": {"build_target_automerge": True}, "env": {}}
GREEN = {c: "pass" for c in dm.REQUIRED_CHECKS}


def pr(**over):
    base = {"number": 7, "headRefName": "jr/tick-20261122-1700", "headRefOid": "a" * 40, "baseRefName": "main",
            "author": {"login": "espatlas-jr"}, "isCrossRepository": False, "labels": [{"name": "jr-data"}],
            "createdAt": "2026-11-22T17:01:00Z"}
    base.update(over)
    return base


def state(**over):
    s = {"checks": dict(GREEN), "behind_by": 0, "files": [
        {"path": "data/recipes/b__f/recipe.md", "status": "added"},
        {"path": "data/firmware/f/firmware.md", "status": "added"},
        {"path": "data/firmware/f/signals.json", "status": "added"},
        {"path": "jr/proposed_ledger.json", "status": "modified"},
        {"path": "docs/telemetry/yield.jsonl", "status": "modified"},
        {"path": "docs/telemetry/data-2026-11-22.md", "status": "added"}],
        "bookkeeping_ok": True, "facts_today": 0, "recheck": {"facts": 1, "pass": 1, "problems": []}}
    s.update(over)
    return s


def decide(p=None, s=None, sw=ON, now=NOW):
    return dm.decide(p or pr(), s or state(), switches=sw, now=now)


def test_a_clean_data_pr_merges_at_its_exact_head():
    d = decide()
    assert d["action"] == "merge" and d["head"] == "a" * 40, d


@pytest.mark.parametrize("sw, why", [
    ({"autonomy": {}, "env": {}}, "build_target_automerge"),
    ({"autonomy": {"build_target_automerge": True}, "env": {"JR_TICK_AUTOMERGE": "0"}}, "JR_TICK_AUTOMERGE"),
])
def test_either_switch_off_means_no_merge(sw, why):
    d = decide(sw=sw)
    assert d["action"] == "skip" and why in d["why"]


@pytest.mark.parametrize("over, why", [
    (dict(author={"login": "someone"}), "author"),
    (dict(isCrossRepository=True), "fork"),
    (dict(baseRefName="dev"), "base"),
    (dict(headRefName="feat/x"), "branch"),
    (dict(labels=[]), "label"),
])
def test_only_jrs_own_labelled_tick_prs_are_eligible(over, why):
    d = decide(p=pr(**over))
    assert d["action"] == "skip" and why in d["why"], d


def test_pending_checks_wait_and_a_failed_check_never_merges():
    assert decide(s=state(checks={**GREEN, "claims": "pending"}))["action"] == "wait"
    d = decide(s=state(checks={**GREEN, "claims": "fail"}))
    assert d["action"] == "skip" and "claims" in d["why"]
    d = decide(s=state(checks={k: v for k, v in GREEN.items() if k != "quotes"}))
    assert d["action"] == "skip" and "quotes" in d["why"]                    # a missing required check never passes


def test_a_branch_behind_main_is_merged_when_github_allows_and_updated_when_it_refuses():
    """2026-11-26: GitHub's protection decides; an Actions-token update first would trigger no CI and strand the PR."""
    assert decide(s=state(behind_by=3))["action"] == "merge"

    class Refuses(FakeGh):
        def __call__(self, *a):
            self.calls.append(a)
            if a[:2] == ("pr", "merge"):
                raise RuntimeError("Pull request is not up to date with the base branch")
            return ""
    gh = Refuses()
    dm.act(gh, "o/r", {"pr": 7, "head": "a" * 40, "action": "merge", "why": ""})
    assert gh.calls[-1] == ("api", "-X", "PUT", "repos/o/r/pulls/7/update-branch", "-f", f"expected_head_sha={'a' * 40}")


@pytest.mark.parametrize("files, why", [
    ([{"path": "data/recipes/b__f/recipe.md", "status": "modified"}], "existing record"),
    ([{"path": "data/recipes/b__f/recipe.md", "status": "removed"}], "existing record"),
    ([{"path": "data/boards/x/y/board.md", "status": "added"}], "scope"),
    ([{"path": "jr/tick.py", "status": "modified"}], "scope"),
    ([{"path": "data/firmware/g/signals.json", "status": "added"}], "signals"),     # no new firmware g in the PR
])
def test_anything_outside_the_data_scope_never_merges(files, why):
    d = decide(s=state(files=files))
    assert d["action"] == "skip" and why in d["why"], d


def test_bookkeeping_that_removes_entries_never_merges():
    d = decide(s=state(bookkeeping_ok=False))
    assert d["action"] == "skip" and "bookkeeping" in d["why"]


def test_the_fact_limits_hold():
    many = [{"path": f"data/recipes/b{i}__f/recipe.md", "status": "added"} for i in range(dm.MAX_FACTS_PER_PR + 1)]
    assert "per PR" in decide(s=state(files=many))["why"]
    assert "per day" in decide(s=state(facts_today=dm.MAX_FACTS_PER_DAY))["why"]


def test_a_stalled_pr_is_closed_as_a_timeout_not_a_rejection():
    d = decide(p=pr(createdAt="2026-11-22T10:00:00Z"), s=state(checks={**GREEN, "claims": "fail"}))
    assert d["action"] == "close-timeout"


def test_bookkeeping_transition_rule():
    base = {"by_id": {"a": {"status": "proposed"}}, "by_repo": {"o/r": {}}}
    assert dm.keys_kept(base, {"by_id": {"a": {"status": "expired"}, "b": {}}, "by_repo": {"o/r": {}}}, ("by_id", "by_repo"))
    assert not dm.keys_kept(base, {"by_id": {}, "by_repo": {"o/r": {}}}, ("by_id", "by_repo"))
    assert dm.lines_appended("x\ny\n", "x\ny\nz\n") and not dm.lines_appended("x\ny\n", "x\nz\n")


def test_quarantine_prs_have_no_machine_path_a_person_merges_them():
    """Slice 2 PR E (2026-11-29): jr/kinds.py marks quarantine "no machine path"; even an in-scope one is skipped."""
    q = pr(headRefName="jr/quarantine-20261122", labels=[{"name": "jr-quarantine"}])
    ok = state(files=[{"path": "data/quarantine.json", "status": "modified"}], facts_today=999)
    d = decide(p=q, s=ok)
    assert d["action"] == "skip" and "no machine path" in d["why"]
    bad = state(files=[{"path": "data/quarantine.json", "status": "modified"}, {"path": "data/recipes/b__f/recipe.md", "status": "removed"}])
    assert decide(p=q, s=bad)["action"] == "skip"


def test_the_workflow_installs_what_the_script_imports():
    """2026-11-23: every jr-data-merge run since #2007 failed with No module named 'yaml': the workflow ran the
    script without installing its imports. The workflow must install them before running it."""
    import yaml
    from pathlib import Path
    wf = yaml.safe_load((Path(__file__).resolve().parent.parent / ".github" / "workflows" / "jr-data-merge.yml").read_text())
    steps = wf["jobs"]["decide"]["steps"]
    run_at = next(i for i, s in enumerate(steps) if "scripts/data_merge.py" in str(s.get("run", "")))
    installs = " ".join(str(s.get("run", "")) for s in steps[:run_at])
    for need in ("pyyaml", "jsonschema", "-e trusted/apps/core"):     # slice 4: core comes from the jr-trusted tag
        assert need in installs, need


def test_the_workflow_installs_the_image_parser_the_lab_check_needs():
    """#2298 review: the lab path (check_lab -> esp_image.validate_merged) imports the pinned esptool. Installed from the
    tag (trusted form), like core, before data_merge runs."""
    import yaml
    from pathlib import Path
    wf = yaml.safe_load((Path(__file__).resolve().parent.parent / ".github" / "workflows" / "jr-data-merge.yml").read_text())
    steps = wf["jobs"]["decide"]["steps"]
    run_at = next(i for i, s in enumerate(steps) if "scripts/data_merge.py" in str(s.get("run", "")))
    installs = " ".join(str(s.get("run", "")) for s in steps[:run_at])
    assert "-r trusted/jr/requirements-image.txt" in installs


def test_every_kill_variable_of_the_kinds_data_merge_merges_reaches_its_step():
    """#2298 review: load_switches reads each kind's kill variable from the environment; a variable the step does not
    export is always '' there, so `JR_LAB=0` would not stop lab merges."""
    import yaml
    from pathlib import Path
    wf = yaml.safe_load((Path(__file__).resolve().parent.parent / ".github" / "workflows" / "jr-data-merge.yml").read_text())
    step = next(s for s in wf["jobs"]["decide"]["steps"] if "scripts/data_merge.py" in str(s.get("run", "")))
    merged = [k for k in kinds.KINDS.values() if k.owner_label in (kinds.DATA_LABEL, kinds.QUARANTINE_LABEL)]
    assert {k.name for k in merged} >= {"bf", "bt", "lab", "quarantine"}
    for k in merged:
        assert step["env"].get(k.kill_variable) == f"${{{{ vars.{k.kill_variable} }}}}", k.name


# --- backfill PRs (root-cause plan, 2026-11-26): own switch, board-only scope, re-derived, fields counted ------------

BF_ON = {"autonomy": {"backfill_automerge": True}, "env": {}}
BOARDS = [{"path": "data/boards/espressif/esp32-devkitc/board.md", "status": "modified"},
          {"path": "data/boards/espressif/esp32-s3-devkitc-1/board.md", "status": "modified"}]


def bf_pr(**over):
    return pr(headRefName="jr/tick-20261126-1300-bf", **over)


def bf_state(**over):
    s = {"checks": dict(GREEN), "behind_by": 0, "files": list(BOARDS), "bookkeeping_ok": True, "facts_today": 0,
         "backfill": {"boards": 2, "pass": 2, "fields": 5, "problems": []}, "fields_today": 0}
    s.update(over)
    return s


def test_a_backfill_pr_every_board_of_which_re_derives_merges():
    d = dm.decide(bf_pr(), bf_state(), switches=BF_ON, now=NOW)
    assert d["action"] == "merge", d


@pytest.mark.parametrize("over, sw, why", [
    ({}, ON, "backfill_automerge"),                                                    # its own switch
    ({"backfill": {"boards": 2, "pass": 1, "fields": 5, "problems": ["esp32-devkitc: FAIL"]}}, BF_ON, "re-deriv"),
    ({"backfill": {"boards": 0, "pass": 0, "fields": 0, "problems": []}}, BF_ON, "nothing"),   # zero claims: never
    ({"files": BOARDS + [{"path": "jr/proposed_ledger.json", "status": "modified"}]}, BF_ON, "scope"),
    ({"files": [{"path": "data/boards/x/y/board.md", "status": "added"}]}, BF_ON, "scope"),
    ({"backfill": {"boards": 2, "pass": 2, "fields": dm.MAX_FIELDS_PER_PR + 1, "problems": []}}, BF_ON, "per PR"),
    ({"fields_today": dm.MAX_FIELDS_PER_DAY}, BF_ON, "per day"),
])
def test_a_backfill_pr_outside_its_rules_never_merges(over, sw, why):
    d = dm.decide(bf_pr(), bf_state(**over), switches=sw, now=NOW)
    assert d["action"] != "merge" and why in d["why"], d


def test_a_build_target_switch_never_merges_a_backfill_and_vice_versa():
    assert dm.decide(pr(), state(), switches=BF_ON, now=NOW)["action"] != "merge"


def test_one_pr_whose_state_cannot_be_read_never_stops_the_run(monkeypatch, capsys):
    """Review BLOCK of #2126: a gather() failure on one PR (a missing dependency, a git error) used to kill the run."""
    import json as _json
    prs = [pr(number=5, headRefName="jr/tick-20261126-1300-bf"), pr(number=6)]
    monkeypatch.setattr(dm.demand_canary, "default_gh", lambda *a: _json.dumps(prs) if a[:2] == ("pr", "list") else "[]")
    def gather(gh, slug, p):
        if p["number"] == 5:
            raise AttributeError("module 'check_claims' has no attribute 'check_board_backfill'")
        return state()
    monkeypatch.setattr(dm, "gather", gather)
    assert dm.main([]) == 0
    out = capsys.readouterr().out
    assert "#5 skip: state unreadable" in out and "#6 " in out


# --- apply on the runner: REST update-branch, deploy confirmation that repairs itself (2026-11-26) ----------------

class FakeGh:
    def __init__(self, answers=None):
        self.calls, self.answers = [], answers or {}

    def __call__(self, *a):
        self.calls.append(a)
        for k, v in self.answers.items():
            if a[:len(k)] == k:
                return v
        return ""


def test_update_branch_goes_through_rest_with_the_expected_head():
    """The runner's gh 2.46 has no `pr update-branch`; REST with expected_head_sha also refuses a moved head."""
    gh = FakeGh()
    dm.act(gh, "o/r", {"pr": 7, "head": "a" * 40, "action": "update-branch", "why": ""})
    assert gh.calls == [("api", "-X", "PUT", "repos/o/r/pulls/7/update-branch", "-f", f"expected_head_sha={'a' * 40}")]


BASE_MD = "---\nid: esp32-devkitc\ntype: board\n---\n"
HEAD_MD = "---\nid: esp32-devkitc\ntype: board\nusb_serial: usb-uart-bridge-unspecified\n---\n"


def _merged(minutes_ago, comments=()):
    return {"number": 9, "headRefName": "jr/tick-20261126-1300-bf", "mergeCommit": {"oid": "m" * 40},
            "mergedAt": (dm.datetime(2026, 11, 26, 18, 0, tzinfo=dm.timezone.utc) - dm.timedelta(minutes=minutes_ago)
                         ).strftime("%Y-%m-%dT%H:%M:%SZ"), "comments": [{"body": b} for b in comments],
            "files": [{"path": "data/boards/espressif/esp32-devkitc/board.md"}]}


def _show(ref, path):
    return BASE_MD if ref.endswith("^1") else HEAD_MD


@pytest.mark.parametrize("live, minutes, expect", [
    ({"usb_serial": "usb-uart-bridge-unspecified"}, 30, "confirmed"),
    ({}, 30, "waiting"),
    ({}, 60, "revalidated"),
    ({}, 130, "unconfirmed"),
])
def test_deploy_confirmation_marks_waits_purges_or_flags_never_a_heal_incident(live, minutes, expect):
    gh, events = FakeGh(), []
    out = dm.confirm_delivery(gh, "o/r", _merged(minutes), now="2026-11-26T18:00:00Z", show=_show,
                              live=lambda board_id: {"frontmatter": live},
                              revalidate=lambda: events.append("revalidate") or {"skipped": "no REVALIDATE_SECRET"})
    assert out == expect
    bodies = " ".join(" ".join(c) for c in gh.calls)
    if expect == "confirmed":
        assert dm.DEPLOYED_MARKER in bodies and events == []
    if expect in ("revalidated", "unconfirmed"):
        assert events == ["revalidate"]                                   # the purge is retried every run
    if expect == "unconfirmed":
        assert dm.UNCONFIRMED_MARKER in bodies and "no REVALIDATE_SECRET" in bodies
    assert not hasattr(dm, "_incident")                                   # review BLOCK of #2129: no heal incident


def test_the_unconfirmed_marker_is_posted_once():
    gh = FakeGh()
    out = dm.confirm_delivery(gh, "o/r", _merged(200, comments=[dm.UNCONFIRMED_MARKER]), now="2026-11-26T18:00:00Z",
                              show=_show, live=lambda b: {"frontmatter": {}}, revalidate=lambda: {"ok": True})
    assert out == "unconfirmed" and not any(c[:2] == ("pr", "comment") for c in gh.calls)


def test_an_already_confirmed_delivery_is_not_checked_again():
    out = dm.confirm_delivery(FakeGh(), "o/r", _merged(30, comments=[dm.DEPLOYED_MARKER]), now="2026-11-26T18:00:00Z",
                              show=_show, live=lambda b: pytest.fail("no live read"), revalidate=None)
    assert out == "done"


# --- main's checker re-checks every fact at merge time (2026-11-28, #2100) -------------------------------------------

@pytest.mark.parametrize("rc, why", [
    (None, "no fact re-checked"),
    ({"facts": 0, "pass": 0, "problems": []}, "no fact re-checked"),
    ({"facts": 1, "pass": 0, "problems": ["esp32-pico-kit__openmqttgateway: FAIL product name"]}, "product name"),
    ({"facts": 2, "pass": 2, "problems": []}, "does not pass every fact"),        # re-checked count != added count
])
def test_a_fact_main_s_checker_does_not_pass_now_never_merges_whatever_its_claims_check_said(rc, why):
    d = decide(s=state(recheck=rc))
    assert d["action"] == "skip" and why in d["why"], d


def test_recheck_judges_added_build_target_recipes_with_main_s_checker(monkeypatch):
    import check_claims
    import claims_pio_sources as src
    rec = "---\nid: b__f\ntype: recipe\nboard: b\nfirmware: f\nstatus: build-target\n---\n"
    seen = []
    monkeypatch.setattr(check_claims, "check_recipe",
                        lambda fm, fw, boards, http, index, names=None: seen.append((fm["id"], names is not None))
                        or {"id": fm["id"], "verdict": check_claims.FAIL, "reasons": ["product name: x"]})
    monkeypatch.setattr(src, "Http", lambda: None)
    monkeypatch.setattr(src, "PlatformIndex", lambda http: None)
    files = [{"path": "data/recipes/b__f/recipe.md", "status": "added"}, {"path": "jr/proposed_ledger.json", "status": "modified"}]
    r = dm._recheck(files, lambda ref, path: rec if path.endswith("recipe.md") else None, 7)
    assert r == {"facts": 1, "pass": 0, "problems": ["b__f: FAIL product name: x"]} and seen == [("b__f", True)]


# --- jr-data-merge owns -bf and -bt (Jr full-autonomy slice 1, 2026-11-29) ----------------------------------------
# A -bf whose checks are green but which this coordinator keeps skipping (re-derivation refused, scope, a per-PR cap)
# was never closed: only a FAILED check timed out, and the tick publishes no backfill while one is open. An eligible
# -bf/-bt older than its kind's timeout that still cannot merge is now closed as a timeout (a re-queue, never a veto).
# A daily cap is a rate limit that resets tomorrow: it never times out. Nor does a switch off, a wait or an ineligible PR.

STALE = "2026-11-22T10:00:00Z"                                     # 8 h before NOW, past the 6 h timeout
BT_ON = {"autonomy": {"build_target_automerge": True}, "env": {}}


def bt_pr(**over):
    return pr(headRefName="jr/tick-20261122-0930-bt", **over)


def test_a_stale_backfill_that_keeps_failing_its_re_derivation_times_out():
    s = bf_state(backfill={"boards": 2, "pass": 1, "fields": 5, "problems": ["esp32-devkitc: FAIL"]})
    d = dm.decide(bf_pr(createdAt=STALE), s, switches=BF_ON, now=NOW)
    assert d["action"] == "close-timeout" and "re-deriv" in d["why"], d


@pytest.mark.parametrize("over", [
    {"files": [{"path": "data/boards/x/y/board.md", "status": "added"}]},                       # scope
    {"backfill": {"boards": 0, "pass": 0, "fields": 0, "problems": []}},                         # nothing re-derived
    {"backfill": {"boards": 2, "pass": 2, "fields": dm.MAX_FIELDS_PER_PR + 1, "problems": []}},  # per-PR cap: never passes
])
def test_every_stale_backfill_skip_that_can_never_pass_times_out(over):
    assert dm.decide(bf_pr(createdAt=STALE), bf_state(**over), switches=BF_ON, now=NOW)["action"] == "close-timeout"


def test_a_stale_build_target_pr_main_s_checker_refuses_times_out():
    s = state(recheck={"facts": 1, "pass": 0, "problems": ["b__f: product name"]})
    d = dm.decide(bt_pr(createdAt=STALE), s, switches=BT_ON, now=NOW)
    assert d["action"] == "close-timeout" and "main's checker" in d["why"], d


def test_a_daily_cap_never_times_out_it_resets_tomorrow():
    d = dm.decide(bf_pr(createdAt=STALE), bf_state(fields_today=dm.MAX_FIELDS_PER_DAY), switches=BF_ON, now=NOW)
    assert d["action"] == "skip" and "per day" in d["why"], d
    d = dm.decide(bt_pr(createdAt=STALE), state(facts_today=dm.MAX_FACTS_PER_DAY), switches=BT_ON, now=NOW)
    assert d["action"] == "skip" and "per day" in d["why"], d


@pytest.mark.parametrize("p, s, sw, action", [
    (bf_pr(createdAt=STALE), bf_state(), ON, "skip"),                                            # its switch is off
    (bf_pr(createdAt=STALE), bf_state(), {"autonomy": {"backfill_automerge": True}, "env": {"JR_TICK_AUTOMERGE": "0"}}, "skip"),
    (bf_pr(createdAt=STALE, author={"login": "someone"}), bf_state(), BF_ON, "skip"),           # not Jr's
    (bf_pr(createdAt=STALE), bf_state(checks={**GREEN, "claims": "pending"}), BF_ON, "wait"),   # still running
    (bf_pr(), bf_state(backfill={"boards": 2, "pass": 1, "fields": 5, "problems": ["x"]}), BF_ON, "skip"),  # fresh
])
def test_a_switch_off_an_ineligible_a_running_or_a_fresh_pr_is_never_timed_out(p, s, sw, action):
    assert dm.decide(p, s, switches=sw, now=NOW)["action"] == action


def test_a_clean_stale_backfill_still_merges():
    assert dm.decide(bf_pr(createdAt=STALE), bf_state(), switches=BF_ON, now=NOW)["action"] == "merge"



# --- jr-data-merge owns held-back AUTO PRs (Jr full-autonomy slice 2 PR C, 2026-11-29) ----------------------------
# An AUTO tick or demand PR whose auto-merge publish never armed has no merger. After HELD_HOURS it is closed as a
# plain timeout (a re-queue: the next tick or demand run proposes again); never merged here, never a veto.

def held(**over):
    p = {"number": 31, "headRefName": "jr/tick-20261129-0300", "headRefOid": "c" * 40, "baseRefName": "main",
         "author": {"login": "espatlas-jr"}, "isCrossRepository": False, "isDraft": False, "labels": [],
         "autoMergeRequest": None, "createdAt": "2026-11-22T10:00:00Z"}                      # 8 h before NOW
    p.update(over)
    return p


def test_a_held_back_auto_tick_or_demand_pr_times_out_after_six_hours():
    assert dm.HELD_HOURS == 6
    for branch in ("jr/tick-20261129-0300", "jr/demand-20261129-1115"):
        d = dm.decide_held(held(headRefName=branch), now=NOW)
        assert d["action"] == "close-timeout" and "held back" in d["why"], d


@pytest.mark.parametrize("over", [
    {"createdAt": "2026-11-22T14:00:00Z"},                                   # 4 h: not yet
    {"autoMergeRequest": {"enabledAt": "x"}},                                # armed: GitHub's merge owns it
    {"labels": [{"name": "jr-review"}]},                                     # review-routed: the expiry owns it
    {"labels": [{"name": "jr-data"}]},                                       # decide() owns it
    {"headRefName": "jr/tick-20261129-0300-bf"},                             # an owned kind
    {"headRefName": "jr/research-abc"},                                      # the demand canary's
    {"headRefName": "feat/x"},                                               # a person's
    {"author": {"login": "someone"}}, {"isCrossRepository": True}, {"baseRefName": "dev"}, {"isDraft": True},
])
def test_anything_else_is_never_closed_as_held_back(over):
    assert dm.decide_held(held(**over), now=NOW)["action"] == "skip"


# --- Jr autonomy slice 4 (2026-11-30): the merger runs from the jr-trusted tag; switches and catalog from main --------
SKEW = {"differ": ["jr/board_backfill.py"], "own": "aaaa1111", "main": "bbbb2222", "files": ["jr/board_backfill.py"]}
BOARD = "data/boards/acme/b/board.md"


def _rederive_with(monkeypatch, verdict, skew):
    import check_claims
    monkeypatch.setattr(check_claims, "check_board_backfill",
                        lambda *a, **k: {"id": BOARD, "verdict": verdict, "reasons": ["usb_serial differs"]})
    monkeypatch.setitem(dm._SKEW, "v", skew)
    return dm._rederive([{"path": BOARD, "status": "modified"}], lambda ref, path: "---\nid: b\n---\n", 7, "2026-11-30")


def test_a_fail_while_the_tag_and_main_differ_is_inconclusive_with_both_closure_hashes(monkeypatch):
    res = _rederive_with(monkeypatch, "FAIL", SKEW)
    assert res["pass"] == 0 and len(res["problems"]) == 1              # still not mergeable: held, then jr-timeout
    assert "INCONCLUSIVE" in res["problems"][0] and "FAIL" not in res["problems"][0]


def test_the_same_code_at_both_keeps_the_fail(monkeypatch):
    res = _rederive_with(monkeypatch, "FAIL", {**SKEW, "differ": [], "main": "aaaa1111"})
    assert res["problems"][0].startswith(f"{BOARD}: FAIL")


def test_the_switches_come_from_the_state_root(tmp_path):
    (tmp_path / "jr").mkdir()
    (tmp_path / "jr" / "autonomy.json").write_text('{"tick_automerge": true}')
    sw = dm.load_switches(tmp_path, {"JR_TICK_AUTOMERGE": "0"})
    assert sw["autonomy"] == {"tick_automerge": True} and sw["env"]["JR_TICK_AUTOMERGE"] == "0"


# --- a photo into an existing `images` block is one backfilled field (2026-12-05, #2489) ------------------------------
# jr-data-merge skipped #2489 "nothing re-derived: zero backfilled fields" although its `claims` check passed: the count
# took only new top-level keys, so a photo written beside an existing pinout counted 0 (and the deploy check looked for
# nothing). Both read the added fields from the checker's own rule (scripts/check_claims.py).
PHOTO_FIXTURES = dm.REPO / "jr" / "fixtures" / "doc_resolvers" / "adafruit"
PHOTO_BOARD = "data/boards/adafruit/adafruit-feather-esp32-s2-tft/board.md"
PHOTO_URL = "https://www.adafruit.com/product/5300"


def _photo_pr(tmp_path, monkeypatch):
    """The base record (a pinout, no photo) and the head the backfill stage writes from the cited page."""
    import board_backfill
    page = (PHOTO_FIXTURES / "adafruit-feather-esp32-s2-tft.html").read_text()

    def fetch(url):
        return {"ok": True, "status": 200, "text": page} if url == PHOTO_URL else {"ok": False, "status": 404,
                                                                                   "error": "HTTP 404"}
    base = (PHOTO_FIXTURES / "adafruit-feather-esp32-s2-tft.board.md").read_text()
    path = tmp_path / "board.md"
    path.write_text(base)
    board_backfill.backfill_board(path, dm.REPO / "data", fetch, "2026-12-05", fields=("images",))   # only the photo
    monkeypatch.setattr(board_backfill, "default_fetch", fetch)
    monkeypatch.setitem(dm._SKEW, "v", None)
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    head = path.read_text()
    fb, fh = parse_frontmatter_text(base)[0], parse_frontmatter_text(head)[0]
    assert fb["images"].get("pinout") and not fb["images"].get("photo") and fh["images"].get("photo")   # #2489's shape
    assert [k for k in fh if k not in fb] == []                                 # no new top-level key
    return base, head, fb, fh


def test_a_photo_added_beside_an_existing_pinout_is_one_backfilled_field_and_merges(tmp_path, monkeypatch):
    base, head, _, _ = _photo_pr(tmp_path, monkeypatch)
    files = [{"path": PHOTO_BOARD, "status": "modified"}]
    res = dm._rederive(files, lambda ref, path: base if ref == "origin/main" else head, 2489, "2026-12-05")
    assert res == {"boards": 1, "pass": 1, "fields": 1, "problems": []}, res
    d = dm.decide(bf_pr(), bf_state(files=files, backfill=res), switches=BF_ON, now=NOW)
    assert d["action"] == "merge", d


def test_a_photo_added_beside_an_existing_pinout_is_confirmed_only_once_the_live_record_serves_it(tmp_path,
                                                                                                    monkeypatch):
    base, head, fb, fh = _photo_pr(tmp_path, monkeypatch)
    assert dm._added_fields(base, head) == {"images": fh["images"]}
    merged = {**_merged(30), "files": [{"path": PHOTO_BOARD}]}

    def show(ref, path):
        return base if ref.endswith("^1") else head
    stale = dm.confirm_delivery(FakeGh(), "o/r", merged, now="2026-11-26T18:00:00Z", show=show,
                                live=lambda board_id: {"frontmatter": {"images": fb["images"]}}, revalidate=lambda: {})
    live = dm.confirm_delivery(FakeGh(), "o/r", merged, now="2026-11-26T18:00:00Z", show=show,
                               live=lambda board_id: {"frontmatter": {"images": fh["images"]}}, revalidate=lambda: {})
    assert (stale, live) == ("waiting", "confirmed")


# --- the daily field cap sees every gated field it caps, by the same rule (2026-12-05) --------------------------------
# _fields_today matched only `+usb_serial:`/`+download_mode:`/`+getting_started:` lines: images and dimensions_mm never
# counted toward MAX_FIELDS_PER_DAY. Measured on main that day [REAL]: 3 new `images` blocks + 3 photos put into existing
# blocks = 6 gated fields, counted 0.
def _git(repo, *args, date="2026-12-05T10:00:00Z"):
    import os
    import subprocess
    env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date, "GIT_AUTHOR_NAME": "t",
           "GIT_COMMITTER_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_EMAIL": "t@example.com"}
    return subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=repo, env=env, capture_output=True,
                          text=True, check=True).stdout


def _board(fm: str) -> str:
    return f"---\n{fm}---\n\nbody\n"


def _merge_pr(repo, branch, changes: dict, date):
    """A data PR merged into main as a merge commit (jr-data-merge merges with --merge)."""
    _git(repo, "checkout", "-q", "-b", branch, "main")
    for path, text in changes.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", branch, date=date)
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", f"Merge {branch}", branch, date=date)


def _today_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    pinout = "images:\n  pinout: https://example.com/{b}-pinout.png\n"
    base = {f"data/boards/acme/{b}/board.md": _board(f"id: {b}\ntype: board\n" + (pinout.format(b=b) if b < "d" else ""))
            for b in ("a", "b", "c", "d", "e", "f", "g")}
    for path, text in base.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base", date="2026-12-04T20:00:00Z")
    _merge_pr(repo, "yesterday", {"data/boards/acme/g/board.md": _board("id: g\ntype: board\nusb_serial: native\n")},
              "2026-12-04T23:00:00Z")                                              # before 00:00 UTC: not today's
    return repo


def _photo_into_block(b):
    return {f"data/boards/acme/{b}/board.md": _board(
        f"id: {b}\ntype: board\nimages:\n  pinout: https://example.com/{b}-pinout.png\n  photo: https://example.com/{b}.jpg\n")}


def _new_images_block(b):
    return {f"data/boards/acme/{b}/board.md": _board(f"id: {b}\ntype: board\nimages:\n  photo: https://example.com/{b}.jpg\n")}


def test_the_daily_cap_counts_photos_and_new_images_blocks_merged_today(tmp_path):
    repo = _today_repo(tmp_path)
    _merge_pr(repo, "bf-11", {**_new_images_block("d"), **_new_images_block("e")}, "2026-12-05T11:15:00Z")
    _merge_pr(repo, "bf-12", _new_images_block("f"), "2026-12-05T12:15:00Z")
    _merge_pr(repo, "bf-13", {**_photo_into_block("a"), **_photo_into_block("b"), **_photo_into_block("c")},
              "2026-12-05T14:20:00Z")
    _git(repo, "update-ref", "refs/remotes/origin/main", "main")
    assert dm._fields_today(repo, "2026-12-05") == 6


def test_the_daily_cap_still_counts_the_first_flash_fields_once_each(tmp_path):
    repo = _today_repo(tmp_path)
    _merge_pr(repo, "bf-09", {"data/boards/acme/d/board.md": _board(
        "id: d\ntype: board\nusb_serial: native\ndownload_mode:\n  method: boot-button\ngetting_started: x\n")},
        "2026-12-05T09:15:00Z")
    _merge_pr(repo, "body-only", {"data/boards/acme/e/board.md": "---\nid: e\ntype: board\n---\n\nnew body\n"},
              "2026-12-05T10:15:00Z")
    _git(repo, "update-ref", "refs/remotes/origin/main", "main")
    assert dm._fields_today(repo, "2026-12-05") == 3
