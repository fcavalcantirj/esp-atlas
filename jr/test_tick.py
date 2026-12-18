"""Tests for jr/tick.py — the hourly tick skeleton, run entirely on recorders.

No test here runs git, gh, validate.py, pytest, Telegram or the network: git/gh are scripted
recorders, the gauge/guard/notifier/pr_state/revalidate are injected fakes, and the "worktree"
is a tmp_path. A dry run copies tick.REPO, so every test points it at a tmp checkout with a known
jr/ state (the `checkout` fixture); the real data/ tree is read by exactly one test (the dry-run
gauge), and the clone's jr/proposed_ledger.json by none.

Run: cd jr && python3 -m pytest test_tick.py -v
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import ledger
import memory
import publish
import tick
from budget import Budget

NOW = datetime(2026, 9, 5, 4, 7, tzinfo=timezone.utc)
PROTECTION_RULE = json.dumps({"required_status_checks": {"contexts": ["schema", "tests", "jr-tests"]}})
JR_OWN = {"author": {"login": publish.JR_LOGIN}, "isCrossRepository": False}   # pending_prs.eligible: Jr's own PR


class Proc(SimpleNamespace):
    returncode: int = 0
    stdout: str = ""
    stderr: str = ""


def recorder(script=None):
    calls, script = [], (script or {})

    def fn(*args):
        calls.append(args)
        norm = args[2:] if args[:1] == ("-C",) else args
        for prefix, (rc, out) in script.items():
            if norm[:len(prefix)] == prefix:
                return Proc(returncode=rc, stdout=out)
        return Proc()
    fn.calls = calls
    return fn


def norm(fn):
    return [a[2:] if a[:1] == ("-C",) else a for a in fn.calls]


def gh_ok(rate="4999", prs="[]", protection_rc=0, allow="true", pr_url="https://github.com/o/r/pull/1"):
    return recorder({
        ("api", "rate_limit"): (0, rate + "\n"),
        ("pr", "list", "--author", "espatlas-jr"): (0, json.dumps([{"number": i, "mergedAt": "2026-09-05T00:00:00Z"} for i in range(10)])),   # trust earned
        ("pr", "list"): (0, prs),
        ("api", "repos/o/r/branches/main/protection"): (protection_rc, PROTECTION_RULE if protection_rc == 0 else ""),
        ("api", "repos/o/r", "-q", ".allow_auto_merge"): (0, allow),
        ("pr", "create"): (0, pr_url + "\n"),
    })


SIGNALS_REFRESH = "M\0data/firmware/x/signals.json\0"      # review_routing: AUTO
LEDGER_ONLY = "M\0jr/proposed_ledger.json\0"                # review_routing: AUTO


def git_ok(wt_dir: Path, staged=True, diff="A\0data/firmware/x/firmware.md\0"):
    """`diff` is the staged `--name-status -z` answer; the default (a new firmware) routes REVIEW."""
    return recorder({
        ("remote", "get-url", "origin"): (0, "https://github.com/o/r.git\n"),
        ("rev-parse", "--verify", "origin/main^{commit}"): (0, "6190d21abc\n"),
        ("rev-parse", "--verify", "HEAD^{commit}"): (0, "6190d21abc\n"),   # the worktree's HEAD
        ("status", "--porcelain"): (0, ""),
        ("diff", "--cached", "--quiet"): (1 if staged else 0, ""),
        ("diff", "--cached", "--name-status", "--no-renames", "-z"): (0, diff),
        ("rev-parse", "HEAD"): (0, "feedbee\n"),
    })


GAUGE = lambda d: {"entities": {"boards": {"pct": 42.5}}, "overall_pct": 68.2}  # noqa: E731
GUARD_OK = lambda root: {"ok": True, "output": ""}                               # noqa: E731


@pytest.fixture
def wt_dir(tmp_path, monkeypatch):
    """add_worktree is real code over the recorder git; pin its directory to tmp_path."""
    d = tmp_path / "wt"
    d.mkdir()
    (d / "jr").mkdir()
    monkeypatch.setattr(tick.publish.tempfile, "mkdtemp", lambda prefix="": str(d))
    return d


REAL_REPO = tick.REPO
EMPTY_LEDGER = {"by_id": {}, "by_repo": {}}


def write_jr_state(checkout: Path, ledger_doc=None, cooldown_doc=None) -> None:
    """The checkout's committed Jr decisions (jr/proposed_ledger.json, jr/board_cooldown.json)."""
    (checkout / "jr").mkdir(parents=True, exist_ok=True)
    (checkout / "jr" / "proposed_ledger.json").write_text(json.dumps(ledger_doc or EMPTY_LEDGER, indent=2) + "\n")
    (checkout / "jr" / "board_cooldown.json").write_text(json.dumps(cooldown_doc or {"by_board": {}}, indent=2) + "\n")


@pytest.fixture(autouse=True)
def checkout(tmp_path, monkeypatch):
    """A dry run copies tick.REPO's data/, docs/ and jr/*.json, then reconciles the copied ledger
    against gh. Pointed at the real clone, a test would read whatever the clone's ledger holds — and
    an open jr-review PR's `proposed` entries make the dry run `gh pr view` them (#1434, #1439 broke
    every tick PR's jr-tests that way). Every test here gets a tmp checkout with a known, empty state."""
    root = tmp_path / "checkout"
    (root / "data" / "firmware").mkdir(parents=True)
    (root / "docs" / "telemetry").mkdir(parents=True)
    write_jr_state(root)
    monkeypatch.setattr(tick, "REPO", root)
    return root


def is_read_only_gh(call) -> bool:
    """The gh calls a dry run may make: preflight reads, and `gh pr view <ref> --json …` (the
    memory step's PR-state and open-PR file reads). Anything else may write to GitHub."""
    if call[:2] == ("pr", "view"):
        return "--json" in call
    return call[:2] in (("api", "rate_limit"), ("pr", "list"), ("api", "repos/o/r/rules/branches/main"),
                        ("api", "repos/o/r/branches/main/protection"), ("api", "repos/o/r"))


NO_SNAPSHOT = lambda root, date: (None, None, [])   # noqa: E731 — default: write no trend paths
NO_DEMAND = lambda root, date: None                 # noqa: E731 — default: no demand snapshot → no steer


def run(**kw):
    kw.setdefault("now", NOW)
    kw.setdefault("gauge", GAUGE)
    kw.setdefault("guard", GUARD_OK)
    kw.setdefault("notifier", None)
    kw.setdefault("snapshot", NO_SNAPSHOT)
    kw.setdefault("demand", NO_DEMAND)
    kw.setdefault("env", {})
    kw.setdefault("stages", [])
    kw.setdefault("budget", Budget(clock=lambda: 0.0))
    return tick.run_tick(**kw)


# --- dry run -----------------------------------------------------------------------------------

def test_dry_run_prints_gauge_allocation_and_nothing_to_do_and_writes_nothing(capsys, tmp_path):
    git, gh = git_ok(tmp_path), gh_ok()
    r = run(dry_run=True, git=git, gh=gh)
    out = capsys.readouterr().out
    assert not r.aborted
    assert "jr-tick (dry-run)" in out and "boards 42.5%" in out
    assert "boards 42.5% -> A0/B0 (no content stages registered)" in out
    # a real tick always writes the day's trend snapshot, so the dry run says so instead of "nothing to do"
    assert "no PR (dry-run)" in out and "would write" in out and "docs/telemetry/data-trend.jsonl[row 2026-09-05]" in out
    # read-only: no worktree, no add/commit/push, no PR, only read calls to gh — and with an empty
    # ledger and no open PRs, nothing for the memory step to `gh pr view`
    assert all(c[0] not in ("worktree", "add", "commit", "push", "checkout") for c in norm(git))
    assert all(is_read_only_gh(c) and c[:2] != ("pr", "view") for c in gh.calls)
    assert r.memory == {} and any("dry-run" in w for w in r.warnings)


def test_dry_run_reads_the_checkout_ledger_not_the_real_clone(checkout, tmp_path):
    proposed = {"id": "fw-under-review", "repo": "o/fw-under-review", "status": "proposed", "reason": None,
                "pr_ref": "#9999", "timestamp": NOW.isoformat(), "expires": None}
    write_jr_state(checkout, {"by_id": {"fw-under-review": proposed}, "by_repo": {"o/fw-under-review": "fw-under-review"}})
    gh = gh_ok()
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh)
    assert not r.aborted
    # the seeded entry (not the clone's ledger) is what the memory step settles
    # the reconciler's reader also reads closedAt, labels and comments: a machine close is a timeout, never a veto
    assert [c for c in gh.calls if c[:2] == ("pr", "view")] == [("pr", "view", "#9999", "--json",
                                                                 "state,mergedAt,closedAt,labels,comments")]
    assert all(is_read_only_gh(c) for c in gh.calls), [c for c in gh.calls if not is_read_only_gh(c)]
    assert json.loads((checkout / "jr" / "proposed_ledger.json").read_text())["by_id"]["fw-under-review"] == proposed


def test_read_only_gh_allows_pr_view_only_with_json():
    assert is_read_only_gh(("pr", "view", "#9999", "--json", "state,mergedAt"))
    assert not is_read_only_gh(("pr", "view", "#9999", "--web"))
    assert not is_read_only_gh(("pr", "close", "#9999"))
    assert not is_read_only_gh(("pr", "merge", "#9999", "--auto"))


def _fake_stage_modules(monkeypatch, calls):
    import stage_admit
    import stage_admit_topics
    import stage_boardmap
    import stage_backfill
    import stage_popularity_refresh
    monkeypatch.setattr(stage_backfill, "run", lambda ctx, budget, fetch=None, link_get=None: calls.append(("backfill", budget)) or tick.StageResult("backfill", summary=f"backfilled {budget}"))
    monkeypatch.setattr(stage_boardmap, "run", lambda ctx, budget, only=None: calls.append(("boardmap", budget)) or tick.StageResult("boardmap", summary=f"mapped {budget}"))
    monkeypatch.setattr(stage_admit, "run", lambda ctx, budget, call_share=1.0: calls.append(("admit", budget, round(call_share, 2))) or tick.StageResult("admit", summary=f"scored {budget}"))
    monkeypatch.setattr(stage_admit_topics, "run", lambda ctx, budget: calls.append(("admit_topics", budget)) or tick.StageResult("admit_topics", summary=f"scored {budget}"))
    def popularity_refresh(ctx):
        calls.append(("popularity_refresh",))
        return tick.StageResult("popularity_refresh")
    popularity_refresh.produces_review = False
    monkeypatch.setattr(stage_popularity_refresh, "run", popularity_refresh)


def test_hourly_path_runs_the_content_stages_from_the_split_heavier_first(capsys, tmp_path, monkeypatch):
    calls = []
    _fake_stage_modules(monkeypatch, calls)
    r = run(git=git_ok(tmp_path), gh=gh_ok(), stages=None)   # None → hourly, not the manual override
    out = capsys.readouterr().out
    assert not r.aborted
    assert "boards 42.5% -> backfill 4 / firmware 2 (hourly)" in out   # allocate(42.5, 6): backfill-heavy (finite thin)
    # backfill runs first; firmware (2 units) → admit 1 + boardmap 1; topics always runs last, fixed budget
    assert calls == [("backfill", 4), ("admit", 1, 0.5), ("boardmap", 1), ("admit_topics", tick.TOPICS_PER_TICK)]
    assert [s["name"] for s in r.stages] == ["backfill", "admit", "boardmap", "admit_topics"]
    assert "backfilled 4" in out and "mapped 1" in out and "scored 1" in out


def test_hourly_stages_backfill_first_then_firmware_and_skip_empty_tracks(monkeypatch):
    calls = []
    _fake_stage_modules(monkeypatch, calls)
    for fn in tick.hourly_stages({"backfill": 4, "firmware": 2}):   # finite thin
        fn(None)
    assert calls == [("backfill", 4), ("admit", 1, 0.5), ("boardmap", 1), ("admit_topics", tick.TOPICS_PER_TICK)]
    calls.clear()
    for fn in tick.hourly_stages({"backfill": 2, "firmware": 4}):   # finite covered
        fn(None)
    assert calls == [("backfill", 2), ("admit", 2, 0.5), ("boardmap", 2), ("admit_topics", tick.TOPICS_PER_TICK)]
    calls.clear()
    for fn in tick.hourly_stages({"backfill": 3, "firmware": 0}):   # firmware track empty
        fn(None)
    assert calls == [("backfill", 3), ("admit_topics", tick.TOPICS_PER_TICK)]
    calls.clear()
    for fn in tick.hourly_stages({"backfill": 0, "firmware": 3}):   # backfill track empty; boardmap takes odd unit
        fn(None)
    assert calls == [("admit", 1, 0.33), ("boardmap", 2), ("admit_topics", tick.TOPICS_PER_TICK)]
    calls.clear()


def test_hourly_stages_topics_stage_runs_even_with_both_tracks_empty(monkeypatch):
    """Additive: the topics stage is NOT gated by the allocator's split at all (unlike backfill/
    admit/boardmap, which vanish when their track gets 0 units) — it always runs, fixed at
    TOPICS_PER_TICK, independent of boards-completion gauge or demand steer."""
    calls = []
    _fake_stage_modules(monkeypatch, calls)
    fns = tick.hourly_stages({"backfill": 0, "firmware": 0})
    assert len(fns) == 1
    for fn in fns:
        fn(None)
    assert calls == [("admit_topics", tick.TOPICS_PER_TICK)]


def test_dry_run_with_real_gauge_reads_the_repo_tree(checkout, tmp_path):
    if not (REAL_REPO / "data" / "boards").is_dir():
        pytest.skip("tick.py is not inside the repo (scratch run)")
    # the real catalog and the gauge's scripts/, but the checkout's known jr/ state, never the clone's
    shutil.rmtree(checkout / "data")
    (checkout / "data").symlink_to(REAL_REPO / "data")
    (checkout / "scripts").symlink_to(REAL_REPO / "scripts")
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), gauge=tick.default_gauge)
    assert not r.aborted and r.boards_pct is not None and 0 < r.boards_pct < 100


def test_dry_run_only_warns_when_protection_is_missing(tmp_path):
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(protection_rc=1))
    assert not r.aborted and any("branch protection" in w for w in r.warnings)


# --- preflight aborts --------------------------------------------------------------------------

def test_aborts_on_low_rate_limit_before_any_worktree(tmp_path):
    git = git_ok(tmp_path)
    r = run(git=git, gh=gh_ok(rate="120"))
    assert r.aborted == "GitHub rate limit low: 120 < 500"
    assert all(c[0] != "worktree" for c in norm(git))


def test_aborts_when_a_tick_pr_is_open_too_long(tmp_path):
    old = (NOW - timedelta(hours=4)).isoformat().replace("+00:00", "Z")
    prs = json.dumps([{"number": 7, "createdAt": old, "headRefName": "jr/tick-20260905-0007", **JR_OWN},
                      {"number": 8, "createdAt": old, "headRefName": "feat/human-branch"}])
    r = run(git=git_ok(tmp_path), gh=gh_ok(prs=prs))
    assert r.aborted.startswith("a Jr tick PR has been open > 3 h: #7")


def test_recent_tick_pr_does_not_abort(tmp_path, wt_dir):
    recent = (NOW - timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
    prs = json.dumps([{"number": 9, "createdAt": recent, "headRefName": "jr/tick-20260905-0337", "files": [], "changedFiles": 0,
                       **JR_OWN}])
    r = run(git=git_ok(wt_dir), gh=gh_ok(prs=prs))
    assert not r.aborted


def test_real_run_aborts_red_when_main_is_unprotected(tmp_path):
    git = git_ok(tmp_path)
    r = run(git=git, gh=gh_ok(protection_rc=1))
    assert r.aborted.startswith("branch protection:")
    assert all(c[0] != "worktree" for c in norm(git))


def test_aborts_when_gh_is_unavailable(tmp_path):
    r = run(git=git_ok(tmp_path), gh=recorder({("api", "rate_limit"): (1, "")}))
    assert "gh unavailable" in r.aborted


# --- real run: worktree + memory + no stages ----------------------------------------------------

def test_real_run_with_a_memory_change_uses_a_worktree_and_ships_the_ledger_only(wt_dir):
    # a proposed record whose PR was closed → permanent rejection, written INSIDE the worktree,
    # and shipped as a ledger-only PR (no data paths, so no guard)
    lp = wt_dir / "jr" / "proposed_ledger.json"
    ledger.record_proposed("gone", "o/gone", pr_ref="https://github.com/o/r/pull/3", path=lp)
    git, gh = git_ok(wt_dir), gh_ok()
    reval_calls = []

    r = run(git=git, gh=gh, pr_state=lambda ref: "closed", revalidate=lambda s: reval_calls.append(s) or {"ok": True})

    assert not r.aborted
    assert r.base_sha == "6190d21"
    assert r.memory == {"expired": 0, "merged": 0, "rejected": 1, "removed": 0, "catalogued": 0}
    assert memory.load(lp)["by_id"]["gone"]["status"] == "rejected"
    assert reval_calls == []                                   # nothing merged → no purge
    assert r.guard is None                                     # no data written → no guard
    assert r.publish["published"] and r.publish["paths"] == ["jr/proposed_ledger.json"]
    calls = norm(git)
    i = calls.index(("fetch", "origin", "main"))
    assert calls[i + 1] == ("worktree", "prune")
    assert calls[i + 2] == ("rev-parse", "--verify", "origin/main^{commit}")
    assert calls[i + 3] == ("worktree", "add", "--detach", str(wt_dir), "6190d21abc")   # the resolved commit
    assert all(c[0] != "worktree" for c in calls[:i])            # nothing before the fetch
    assert ("worktree", "remove", "--force", str(wt_dir)) in calls
    assert ("add", "--", "jr/proposed_ledger.json") in calls


def test_truly_quiet_run_publishes_nothing(wt_dir):
    git, gh = git_ok(wt_dir), gh_ok()
    r = run(git=git, gh=gh, pr_state=lambda ref: "open")
    assert not r.aborted and r.memory == {"expired": 0, "merged": 0, "rejected": 0, "removed": 0, "catalogued": 0}
    assert r.publish is None and "nothing to do" in tick.report.render_line(r)
    calls = norm(git)
    assert all(c[0] not in ("add", "commit", "push", "checkout") for c in calls)
    assert ("worktree", "remove", "--force", str(wt_dir)) in calls
    assert all(c[:2] != ("pr", "create") for c in gh.calls)


def test_merged_pr_triggers_the_catalog_purge_with_the_secret(wt_dir):
    lp = wt_dir / "jr" / "proposed_ledger.json"
    ledger.record_proposed("done", "o/done", pr_ref="https://github.com/o/r/pull/4", path=lp)
    seen = []
    r = run(git=git_ok(wt_dir), gh=gh_ok(), env={"REVALIDATE_SECRET": "s3"},
            pr_state=lambda ref: "merged", revalidate=lambda s: seen.append(s) or {"ok": True, "status": 200})
    assert r.memory["merged"] == 1 and seen == ["s3"] and r.revalidate == {"ok": True, "status": 200}


# --- real run: a stage that writes -------------------------------------------------------------

def _stage(paths, needs_human=False, admitted=1, rejects=None):
    def stage(ctx):
        assert ctx.root and ctx.ledger_path == ctx.root / "jr" / "proposed_ledger.json"
        return tick.StageResult("fake", paths=paths, summary="wrote", needs_human=needs_human,
                                admitted=admitted, rejects=rejects or {})
    return stage


def test_stage_output_is_guarded_then_published_with_auto_merge(wt_dir):
    git, gh = git_ok(wt_dir, diff=SIGNALS_REFRESH), gh_ok()     # a low-risk diff: the AUTO route
    guard_calls = []
    r = run(git=git, gh=gh, stages=[_stage(["data/firmware/x"], rejects={"fork": 2})],
            guard=lambda root: guard_calls.append(root) or {"ok": True, "output": ""})
    assert not r.aborted and guard_calls == [wt_dir]
    assert r.admitted == 1 and r.rejects == {"fork": 2}
    assert r.publish["published"] and r.publish["auto_merge"] and r.publish["pr_url"] == "https://github.com/o/r/pull/1"
    calls = norm(git)
    assert ("add", "--", "data/firmware/x", "jr/proposed_ledger.json") in calls
    assert any(c[:3] == ("checkout", "-q", "-B") and c[3] == "jr/tick-20260905-0407" for c in calls)
    assert ("push", "-u", "origin", "jr/tick-20260905-0407") in calls
    merge = gh.calls[-1]                     # armed at the exact head it pushed (slice 2 PR C, 2026-11-29)
    assert merge[:5] == ("pr", "merge", "https://github.com/o/r/pull/1", "--auto", "--squash")
    assert merge[5] == "--match-head-commit" and merge[6]
    assert calls[-3:] == [("worktree", "remove", "--force", str(wt_dir)), ("worktree", "prune"),
                          ("branch", "-D", "jr/tick-20260905-0407")]
    body = [c for c in gh.calls if c[:2] == ("pr", "create")][0]
    assert "- **fake** — wrote" in body[body.index("--body") + 1]


def test_a_stage_review_list_reaches_the_published_pr_body(wt_dir):
    """The device-build gate's needs_review repos are for the owner: they must survive the trip
    from StageResult.review into the PR body the owner reads."""
    review = [{"id": "zap", "repo": "z/zap", "kind": "arduino_sketch", "url": "https://github.com/z/zap/blob/main/zap.ino",
               "why": "a .ino but no ESP board named"}]

    def stage(ctx):
        return tick.StageResult("admit", paths=["data/firmware/x"], summary="wrote", admitted=1,
                                rejects={"needs_review_target": 1}, review=review)
    gh = gh_ok()
    r = run(git=git_ok(wt_dir), gh=gh, stages=[stage])
    assert r.review == review
    body = [c for c in gh.calls if c[:2] == ("pr", "create")][0]
    text = body[body.index("--body") + 1]
    assert "### Not admitted — no ESP target stated" in text and "- `z/zap` (`zap`) — arduino_sketch https://github.com/z/zap/blob/main/zap.ino" in text


def test_needs_human_withholds_auto_merge(wt_dir):
    gh = gh_ok()
    # a low-risk diff, so ONLY the stage's needs_human can withhold auto-merge here
    r = run(git=git_ok(wt_dir, diff=SIGNALS_REFRESH), gh=gh, stages=[_stage(["data/firmware/x"], needs_human=True)])
    assert r.publish["published"] and not r.publish["auto_merge"] and r.publish["route"] == "review"
    assert all(c[:2] != ("pr", "merge") for c in gh.calls)


def test_guard_red_discards_the_worktree_and_publishes_nothing(wt_dir):
    git, gh = git_ok(wt_dir), gh_ok()
    r = run(git=git, gh=gh, stages=[_stage(["data/firmware/x"])], guard=lambda root: {"ok": False, "output": "boom"})
    assert r.aborted.startswith("guard red")
    calls = norm(git)
    assert all(c[0] not in ("add", "commit", "push", "checkout") for c in calls)
    assert ("worktree", "remove", "--force", str(wt_dir)) in calls
    assert all(c[:2] != ("pr", "create") for c in gh.calls)


def test_a_crashing_stage_is_reported_and_the_worktree_still_removed(wt_dir):
    def bad(ctx):
        raise KeyError("oops")
    git = git_ok(wt_dir)
    r = run(git=git, gh=gh_ok(), stages=[bad])
    assert r.aborted == "KeyError: 'oops'"
    assert ("worktree", "remove", "--force", str(wt_dir)) in norm(git)


def test_budget_exhaustion_aborts_cleanly(wt_dir):
    git = git_ok(wt_dir)
    r = run(git=git, gh=gh_ok(), budget=Budget(max_calls=2, clock=lambda: 0.0))
    assert r.aborted.startswith("budget:")
    assert r.budget.startswith("gh calls 2/2")
    # the abort hit during preflight, before any worktree, so nothing to remove
    assert all(c[0] != "worktree" for c in norm(git))


def test_dry_run_never_calls_the_notifier(tmp_path):
    sent = []
    run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), notifier=lambda t: sent.append(t))
    assert sent == []


def test_a_clean_success_prints_but_does_not_notify(wt_dir, capsys):
    sent = []
    r = run(git=git_ok(wt_dir), gh=gh_ok(), notifier=lambda t: sent.append(t))
    assert not r.aborted and not r.needs_human
    out = capsys.readouterr().out
    assert out.strip() == tick.report.render_line(r)
    assert sent == []


def test_an_aborted_tick_notifies(tmp_path):
    sent = []
    r = run(git=git_ok(tmp_path), gh=gh_ok(rate="120"), notifier=lambda t: sent.append(t))
    assert r.aborted
    assert len(sent) == 1 and sent[0] == tick.report.render_line(r)


def test_a_needs_human_tick_notifies(wt_dir):
    sent = []
    r = run(git=git_ok(wt_dir), gh=gh_ok(), stages=[_stage(["data/firmware/x"], needs_human=True)],
            notifier=lambda t: sent.append(t))
    assert not r.aborted and r.needs_human
    assert len(sent) == 1 and sent[0] == tick.report.render_line(r)


def test_a_failing_notifier_never_fails_the_tick(wt_dir):
    def boom(t):
        raise RuntimeError("telegram down")
    r = run(git=git_ok(wt_dir), gh=gh_ok(), notifier=boom)
    assert not r.aborted


# --- data-quality trend snapshot (SPEC-data-trend.md) ------------------------------------------

def test_non_dry_run_writes_the_trend_and_commits_it(wt_dir):
    """A real tick writes docs/telemetry/data-trend.jsonl into the worktree, includes it (and the
    dated md) in the commit pathspec, and stores the row+delta on the report."""
    calls = []

    def snap(root, date):
        calls.append((root, date))
        (root / "docs" / "telemetry").mkdir(parents=True, exist_ok=True)
        (root / "docs" / "telemetry" / "data-trend.jsonl").write_text('{"date":"%s"}\n' % date)
        (root / "docs" / "telemetry" / f"data-{date}.md").write_text("# snap\n")
        return {"date": date, "finite_overall_pct": 41.2, "board_fields": {"usb_serial": {"count": 5}}}, None, \
            ["docs/telemetry/data-trend.jsonl", f"docs/telemetry/data-{date}.md"]

    git = git_ok(wt_dir)
    r = run(git=git, gh=gh_ok(), snapshot=snap)
    assert not r.aborted
    assert calls == [(wt_dir, "2026-09-05")]
    assert (wt_dir / "docs" / "telemetry" / "data-trend.jsonl").exists()
    assert "docs/telemetry/data-trend.jsonl" in r.paths
    assert ("add", "--", "docs/telemetry/data-trend.jsonl",
            "docs/telemetry/data-2026-09-05.md", "jr/proposed_ledger.json") in norm(git)
    assert r.data_row["finite_overall_pct"] == 41.2 and r.data_delta is None


def test_dry_run_does_not_write_the_trend(tmp_path):
    calls = []
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(),
            snapshot=lambda root, date: calls.append((root, date)) or (None, None, []))
    assert not r.aborted and calls == []          # snapshot never called on a dry run
    assert r.data_row is None and "docs/telemetry/data-trend.jsonl" not in r.paths


def test_a_failing_snapshot_warns_but_never_aborts(wt_dir):
    def boom(root, date):
        raise RuntimeError("disk full")
    r = run(git=git_ok(wt_dir), gh=gh_ok(), snapshot=boom)
    assert not r.aborted and any("data snapshot failed" in w for w in r.warnings)
    assert r.data_row is None


def test_the_home_order_rides_the_commit_when_written_and_never_aborts(wt_dir):
    """site-360 leftovers S2b: the weekly docs/telemetry/home-order.json joins the tick's commit like the snapshot."""
    calls = []
    def order(root, date):
        calls.append((root, date))
        (root / "docs" / "telemetry").mkdir(parents=True, exist_ok=True)
        (root / "docs" / "telemetry" / "home-order.json").write_text("{}\n")
        return "docs/telemetry/home-order.json"
    git = git_ok(wt_dir)
    r = run(git=git, gh=gh_ok(), home_order=order)
    assert not r.aborted and calls == [(wt_dir, "2026-09-05")]
    assert "docs/telemetry/home-order.json" in r.paths
    r = run(git=git_ok(wt_dir), gh=gh_ok(), home_order=lambda root, date: None)       # not due: nothing joins
    assert "docs/telemetry/home-order.json" not in r.paths
    def boom(root, date):
        raise RuntimeError("offline")
    r = run(git=git_ok(wt_dir), gh=gh_ok(), home_order=boom)
    assert not r.aborted and any("home order failed" in w for w in r.warnings)
    called = []
    run(dry_run=True, git=git_ok(wt_dir), gh=gh_ok(), home_order=lambda root, date: called.append(1))
    assert called == []                                                               # never on a dry run


def test_the_recipes_seen_file_rides_the_commit_when_written_and_never_aborts(wt_dir):
    """SPEC-monetization.md §7: docs/telemetry/recipes-seen.json joins the tick's commit like the home order."""
    calls = []
    def seen(root, date):
        calls.append((root, date))
        (root / "docs" / "telemetry").mkdir(parents=True, exist_ok=True)
        (root / "docs" / "telemetry" / "recipes-seen.json").write_text("{}\n")
        return "docs/telemetry/recipes-seen.json"
    r = run(git=git_ok(wt_dir), gh=gh_ok(), recipes_seen=seen)
    assert not r.aborted and calls == [(wt_dir, "2026-09-05")]
    assert "docs/telemetry/recipes-seen.json" in r.paths
    r = run(git=git_ok(wt_dir), gh=gh_ok(), recipes_seen=lambda root, date: None)      # nothing new: nothing joins
    assert "docs/telemetry/recipes-seen.json" not in r.paths
    def boom(root, date):
        raise RuntimeError("unreadable")
    r = run(git=git_ok(wt_dir), gh=gh_ok(), recipes_seen=boom)
    assert not r.aborted and any("recipes seen failed" in w for w in r.warnings)
    called = []
    run(dry_run=True, git=git_ok(wt_dir), gh=gh_ok(), recipes_seen=lambda root, date: called.append(1))
    assert called == []                                                               # never on a dry run


def test_main_wires_the_recipes_seen_hook():
    import inspect
    assert "recipes_seen=default_recipes_seen" in inspect.getsource(tick.main)


# --- demand steering (SPEC-demand-steering.md) -------------------------------------------------

def _demand_snap(stale=False, age_days=0, items=None, date="2026-09-05"):
    """A load_latest-shaped return: a docs/demand snapshot + computed stale/age_days."""
    items = items if items is not None else []
    return {"date": date, "stale": stale, "age_days": age_days,
            "window": {"start": "2026-08-08", "end": date}, "count": len(items), "items": items}


# one UNCOVERED firmware gap (steers toward Track B) + a RANKS_POORLY SEO row (must NOT steer)
DEMAND_ITEMS = [
    {"term": "m5stack stick s3", "gap": "UNCOVERED", "weight": 27.0, "impressions": 11, "ctr": 0.0,
     "position": 24.5, "resolved": {"board": "m5stick-s3", "chip": "esp32-s3",
                                    "firmware_token": "m5stack-avatar-mic", "capability": [], "part": None}},
    {"term": "esp32-c6", "gap": "RANKS_POORLY", "weight": 421.59, "impressions": 134, "ctr": 0.0075,
     "position": 31.7, "resolved": {"board": None, "chip": "esp32-c6", "firmware_token": None,
                                    "capability": [], "part": "esp32-c6"}},
]


def test_fresh_demand_snapshot_steers_the_split_and_populates_alignment(capsys, tmp_path, monkeypatch):
    calls = []
    _fake_stage_modules(monkeypatch, calls)
    r = run(git=git_ok(tmp_path), gh=gh_ok(), stages=None,
            demand=lambda root, today: _demand_snap(items=DEMAND_ITEMS))
    out = capsys.readouterr().out
    assert not r.aborted
    assert r.demand_signal is not None and r.demand_signal["bias"] > 0.0      # firmware demand → toward Track B
    # base at boards 42.5% is {4,2}; the +bias moves one unit to firmware → {3,3}
    assert "backfill 3 / firmware 3 (hourly)" in out
    assert r.alignment is not None and r.alignment["uncovered"] == 1
    body = tick.report.render_pr_body(r)
    assert "### Demand alignment" in body
    assert "m5stack stick s3" in body                                          # UNCOVERED → Jr worklist
    assert "RANKS_POORLY (SEO" in body and "esp32-c6" in body                  # SEO list, labelled NOT authoring


def test_stale_demand_snapshot_does_not_steer_and_reports_honestly(capsys, tmp_path, monkeypatch):
    calls = []
    _fake_stage_modules(monkeypatch, calls)
    r = run(git=git_ok(tmp_path), gh=gh_ok(), stages=None,
            demand=lambda root, today: _demand_snap(stale=True, age_days=40, items=DEMAND_ITEMS))
    out = capsys.readouterr().out
    assert not r.aborted
    assert r.demand_signal is None and r.alignment is None                     # stale → no steer
    assert "backfill 4 / firmware 2 (hourly)" in out                          # unbiased base
    body = tick.report.render_pr_body(r)
    assert "stale" in body and "not steering" in body


def test_missing_demand_snapshot_behaves_exactly_as_today(capsys, tmp_path, monkeypatch):
    calls = []
    _fake_stage_modules(monkeypatch, calls)
    r = run(git=git_ok(tmp_path), gh=gh_ok(), stages=None, demand=lambda root, today: None)
    out = capsys.readouterr().out
    assert not r.aborted
    assert r.demand_signal is None and r.alignment is None and r.demand_meta is None
    assert "backfill 4 / firmware 2 (hourly)" in out


def test_a_failing_demand_loader_warns_but_never_aborts(tmp_path, monkeypatch):
    calls = []
    _fake_stage_modules(monkeypatch, calls)

    def boom(root, today):
        raise RuntimeError("demand read blew up")
    r = run(git=git_ok(tmp_path), gh=gh_ok(), stages=None, demand=boom)
    assert not r.aborted and any("demand" in w for w in r.warnings)
    assert r.demand_signal is None


# --- CLI ---------------------------------------------------------------------------------------

def test_main_exit_code_follows_aborted(monkeypatch):
    monkeypatch.setattr(tick, "run_tick", lambda **kw: tick.report.TickReport(when=NOW))
    assert tick.main(["--dry-run"]) == 0
    monkeypatch.setattr(tick, "run_tick", lambda **kw: tick.report.TickReport(when=NOW, aborted="x"))
    assert tick.main(["--dry-run", "--no-telegram", "--max-calls", "10"]) == 1


def test_stages_registry_is_empty_in_phase_two():
    assert tick.STAGES == []


# --- review-driven guards (adversarial review of the tick branch) ------------------------------

def test_a_ledger_only_change_is_published_without_running_the_guard(wt_dir):
    """Memory reconciliation must ship even when no stage wrote, or it dies with the worktree
    and every hourly tick redoes it. No data changed, so validate.py is skipped."""
    lp = wt_dir / "jr" / "proposed_ledger.json"
    ledger.record_proposed("done", "o/done", pr_ref="https://github.com/o/r/pull/4", path=lp)
    git, gh, guard_calls = git_ok(wt_dir, diff=LEDGER_ONLY), gh_ok(), []
    r = run(git=git, gh=gh, pr_state=lambda ref: "merged", revalidate=lambda s: {"ok": True},
            guard=lambda root: guard_calls.append(root) or {"ok": True, "output": ""})
    assert not r.aborted and guard_calls == [] and r.guard is None
    assert r.publish["published"] and r.publish["auto_merge"]
    calls = norm(git)
    assert ("add", "--", "jr/proposed_ledger.json") in calls
    subject = [c for c in calls if c[:1] == ("commit",)][0][-1]
    assert subject.startswith("chore(jr): tick") and "memory reconciliation" in subject


def test_a_pr_merged_after_the_fetch_is_not_rejected_as_removed(wt_dir):
    """Race: the PR settled as merged by gh is catalogued on GitHub but not yet in the worktree."""
    lp = wt_dir / "jr" / "proposed_ledger.json"
    ledger.record_proposed("racy", "o/racy", pr_ref="https://github.com/o/r/pull/5", path=lp)
    r = run(git=git_ok(wt_dir), gh=gh_ok(), pr_state=lambda ref: "merged", revalidate=lambda s: {"ok": True})
    assert r.memory == {"expired": 0, "merged": 1, "rejected": 0, "removed": 0, "catalogued": 0}
    assert memory.load(lp)["by_id"]["racy"]["status"] == "merged"


def test_stale_pr_query_failure_aborts_closed(tmp_path):
    gh = recorder({("api", "rate_limit"): (0, "4999"), ("pr", "list"): (1, "")})
    r = run(git=git_ok(tmp_path), gh=gh)
    assert r.aborted == "gh pr list failed (cannot see open Jr PRs)"


def test_a_failing_worktree_removal_is_a_warning_not_a_lost_report(wt_dir, capsys):
    base = git_ok(wt_dir)

    def git(*args):
        if args[:2] == ("worktree", "remove"):
            raise OSError("fork failed")
        return base(*args)
    git.calls = base.calls
    r = run(git=git, gh=gh_ok())
    assert not r.aborted and any("worktree cleanup failed" in w for w in r.warnings)
    assert "jr-tick 2026-09-05 04:07 UTC" in capsys.readouterr().out


def test_publish_gets_the_uncounted_gh_so_budget_cannot_cut_it_off_mid_publish(wt_dir):
    gh = gh_ok()
    # preflight = rate_limit + pr list + closed pr list (jr/pending_prs.py) + rules + protection +
    # allow_auto_merge = 6 counted calls; the budget is exactly that, so publish's own pr create /
    # pr merge would die if they were counted
    r = run(git=git_ok(wt_dir, diff=SIGNALS_REFRESH), gh=gh, stages=[_stage(["data/firmware/x"])],
            budget=Budget(max_calls=6, clock=lambda: 0.0))
    assert not r.aborted and r.publish["published"] and r.publish["auto_merge"]
    assert r.budget.startswith("gh calls 6/6")


def test_guard_env_points_core_at_the_worktree(tmp_path):
    env = tick.guard_env(tmp_path, base={"PATH": "/usr/bin", "PYTHONPATH": "/x"})
    assert env["ESP_ATLAS_REPO_ROOT"] == str(tmp_path)
    assert env["PYTHONPATH"].split(tick.os.pathsep) == [str(tmp_path / "apps" / "core" / "src"), "/x"]
    assert env["PATH"] == "/usr/bin"


def test_default_guard_runs_validate_in_the_worktree_env_and_skips_the_slow_tests_by_default(tmp_path, monkeypatch):
    runs = []

    def fake_run(argv, **kw):
        runs.append((argv, kw))
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")
    monkeypatch.setattr(tick.subprocess, "run", fake_run)
    monkeypatch.delenv("JR_GUARD_TESTS", raising=False)
    res = tick.default_guard(tmp_path)
    assert res["ok"] and "guard tests skipped" in res["output"]
    assert len(runs) == 1 and runs[0][0][1:] == ["scripts/validate.py"] and runs[0][1]["cwd"] == tmp_path
    assert runs[0][1]["env"]["ESP_ATLAS_REPO_ROOT"] == str(tmp_path)


def test_default_guard_runs_the_ci_tests_only_when_asked(tmp_path, monkeypatch):
    runs = []

    def fake_run(argv, **kw):
        runs.append((argv, kw))
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")
    monkeypatch.setattr(tick.subprocess, "run", fake_run)
    monkeypatch.setenv("JR_GUARD_TESTS", "1")
    assert tick.default_guard(tmp_path) == {"ok": True, "output": "ok"}
    assert runs[0][0][1:] == ["scripts/validate.py"] and runs[1][0][1:3] == ["-m", "pytest"] and runs[1][1]["cwd"] == tmp_path
    for _, kw in runs:
        assert kw["env"]["ESP_ATLAS_REPO_ROOT"] == str(tmp_path)


def test_main_installs_a_sigterm_handler_that_aborts_instead_of_dying(monkeypatch):
    import signal
    monkeypatch.setattr(tick, "run_tick", lambda **kw: tick.report.TickReport(when=NOW))
    tick.main(["--dry-run"])
    handler = signal.getsignal(signal.SIGTERM)
    assert handler is tick._on_sigterm
    with pytest.raises(tick.TickAbort):
        handler(signal.SIGTERM, None)


# --- manual tracks (Phases 3-4) ----------------------------------------------------------------------

def test_stages_for_tracks_build_admit_and_boardmap_stages_and_rejects_unknown_tracks():
    import stage_admit
    import stage_boardmap
    assert tick.stages_for(None, 3) is None
    stages = tick.stages_for("b", 2)
    assert len(stages) == 1 and callable(stages[0])
    stages = tick.stages_for("A", 1)
    assert len(stages) == 1 and callable(stages[0])   # Phase 3 fills it: the admit stage, hand-driven
    stages = tick.stages_for("a", 1)
    assert len(stages) == 1 and callable(stages[0])
    with pytest.raises(SystemExit):
        tick.stages_for("Z", 1)


def test_stages_for_track_a_stage_calls_stage_admit_with_the_budget(monkeypatch):
    import stage_admit
    seen = {}
    monkeypatch.setattr(stage_admit, "run",
                        lambda ctx, budget=3: seen.update(ctx=ctx, budget=budget) or "STAGE-RESULT")
    sentinel = object()
    assert tick.stages_for("A", 2)[0](sentinel) == "STAGE-RESULT"
    assert seen == {"ctx": sentinel, "budget": 2}


def test_main_track_a_passes_the_admit_stage_and_still_reports(monkeypatch):
    seen = {}

    def fake_run(**kw):
        seen.update(kw)
        return tick.report.TickReport(when=NOW)
    monkeypatch.setattr(tick, "run_tick", fake_run)
    assert tick.main(["--dry-run", "--track", "A", "--no-telegram"]) == 0
    assert len(seen["stages"]) == 1


def test_main_passes_track_and_budget_to_run_tick(monkeypatch):
    seen = {}

    def fake_run(**kw):
        seen.update(kw)
        return tick.report.TickReport(when=NOW)
    monkeypatch.setattr(tick, "run_tick", fake_run)
    assert tick.main(["--dry-run", "--track", "B", "--budget", "2", "--no-telegram"]) == 0
    assert seen["dry_run"] is True and len(seen["stages"]) == 1 and seen["telegram"] is False


def test_main_firmware_and_no_auto_merge_flags_reach_the_stage_and_run_tick(monkeypatch):
    seen = {}

    def fake_run(**kw):
        seen.update(kw)
        return tick.report.TickReport(when=NOW)
    monkeypatch.setattr(tick, "run_tick", fake_run)
    called = {}
    import stage_boardmap
    monkeypatch.setattr(stage_boardmap, "run", lambda ctx, budget, only=None: called.update(budget=budget, only=only) or tick.StageResult("boardmap"))
    assert tick.main(["--dry-run", "--track", "B", "--budget", "2", "--firmware", "wled, bruce", "--no-auto-merge", "--no-telegram"]) == 0
    assert seen["auto_merge"] is False and len(seen["stages"]) == 1
    seen["stages"][0](None)
    assert called == {"budget": 2, "only": ["wled", "bruce"]}
    with pytest.raises(SystemExit):
        tick.main(["--dry-run", "--track", "A", "--firmware", "wled", "--no-telegram"])      # --firmware is Track B only


# --- preflight: superseded tick PRs (incident 2026-10-09, #785; the overlap lock: test_tick_lock.py)

STALE = (NOW - timedelta(hours=4)).isoformat().replace("+00:00", "Z")
FRESH = (NOW - timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
BOOKKEEPING = ["jr/proposed_ledger.json", "docs/telemetry/data-trend.jsonl", "docs/telemetry/data-2026-09-05.md"]


def _tick_pr(number, created, mergeable="MERGEABLE", armed=True):
    return {"number": number, "createdAt": created, "headRefName": f"jr/tick-20260905-{number:04d}",
            "mergeable": mergeable, "files": [], "changedFiles": 0,
            "autoMergeRequest": {"enabledAt": created} if armed else None, **JR_OWN}


def gh_with_prs(prs, files=None, view_rc=0, close_rc=0, **kw):
    """gh_ok plus scripted `pr view N --json files` and `pr close N` answers per PR number; `pr list` lists them too."""
    files = files or {}
    listed = [{**pr, "files": [{"path": p} for p in files[pr["number"]]], "changedFiles": len(files[pr["number"]])}
              if pr.get("number") in files else pr for pr in prs]
    base = gh_ok(prs=json.dumps(listed), **kw)

    def fn(*args):
        if args[:2] == ("pr", "view") and args[3:] == ("--json", "files"):
            base.calls.append(args)
            paths = files.get(int(args[2]), [])
            return Proc(returncode=view_rc, stdout=json.dumps({"files": [{"path": p} for p in paths]}) if view_rc == 0 else "")
        if args[:2] == ("pr", "close"):
            base.calls.append(args)
            return Proc(returncode=close_rc)
        return base(*args)
    fn.calls = base.calls
    return fn


def _closes(gh):
    return [c for c in gh.calls if c[:2] == ("pr", "close")]


def test_a_conflicting_bookkeeping_only_tick_pr_is_closed_and_the_tick_proceeds(wt_dir):
    gh = gh_with_prs([_tick_pr(785, FRESH, mergeable="CONFLICTING")], files={785: BOOKKEEPING})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert not r.aborted
    (close,) = _closes(gh)
    assert close[2] == "785" and "--delete-branch" in close
    comment = close[close.index("--comment") + 1]
    assert "superseded" in comment.lower() and "later" in comment.lower()
    assert any("#785" in w and "superseded" in w for w in r.warnings)


def test_a_stale_bookkeeping_only_tick_pr_is_closed_even_when_mergeable(wt_dir):
    gh = gh_with_prs([_tick_pr(780, STALE)], files={780: BOOKKEEPING})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert not r.aborted and [c[2] for c in _closes(gh)] == ["780"]


def test_a_fresh_mergeable_tick_pr_is_left_alone_and_its_files_never_fetched(tmp_path):
    # dry-run (no publish). The triage never reads its files; the ONE files read is the memory
    # step's open-PR hydration, which a dry run runs too (on its throwaway ledger copy).
    gh = gh_with_prs([_tick_pr(790, FRESH)], files={790: BOOKKEEPING})
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh)
    assert not r.aborted and _closes(gh) == [] and not any("superseded" in w for w in r.warnings)
    assert sum(c[:2] == ("pr", "view") and c[3:] == ("--json", "files") for c in gh.calls) == 1


def test_a_stale_conflicting_content_pr_is_never_closed_and_aborts_naming_it(wt_dir):
    gh = gh_with_prs([_tick_pr(781, STALE, mergeable="CONFLICTING")],
                     files={781: BOOKKEEPING + ["data/firmware/x/firmware.md"]})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert _closes(gh) == []        # closing a content PR would permanently reject its firmware
    assert r.aborted.startswith("a Jr tick PR has been open > 3 h: #781 (jr/tick-20260905-0781)")
    assert "conflicting" in r.aborted and "needs a human" in r.aborted


def test_a_stale_mergeable_content_pr_says_it_is_not_conflicting(wt_dir):
    gh = gh_with_prs([_tick_pr(782, STALE)], files={782: ["data/recipes/b__x/recipe.md"]})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert _closes(gh) == [] and "not conflicting" in r.aborted and "needs a human" in r.aborted


def test_a_young_conflicting_content_pr_does_not_abort_yet(wt_dir):
    gh = gh_with_prs([_tick_pr(783, FRESH, mergeable="CONFLICTING")], files={783: ["data/firmware/x/firmware.md"]})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert not r.aborted and _closes(gh) == []


def test_a_pr_with_no_listed_files_is_never_treated_as_bookkeeping(wt_dir):
    gh = gh_with_prs([_tick_pr(784, STALE, mergeable="CONFLICTING")], files={784: []})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert _closes(gh) == [] and "needs a human" in r.aborted


def test_a_failing_files_query_aborts_closed(wt_dir):
    git = git_ok(wt_dir)
    gh = gh_with_prs([_tick_pr(785, FRESH, mergeable="CONFLICTING")], view_rc=1)
    r = run(git=git, gh=gh)
    assert r.aborted == "gh pr view #785 files failed (cannot tell whether it is superseded)"
    assert _closes(gh) == [] and all(c[0] != "worktree" for c in norm(git))


def test_a_failing_pr_list_aborts_closed_before_any_close(wt_dir):
    gh = recorder({("api", "rate_limit"): (0, "4999"), ("pr", "list"): (1, "")})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert r.aborted == "gh pr list failed (cannot see open Jr PRs)" and _closes(gh) == []


def test_a_failing_close_aborts_closed(wt_dir):
    gh = gh_with_prs([_tick_pr(785, FRESH, mergeable="CONFLICTING")], files={785: BOOKKEEPING}, close_rc=1)
    r = run(git=git_ok(wt_dir), gh=gh)
    assert r.aborted == "gh pr close #785 failed (superseded bookkeeping PR still open)"


def test_dry_run_only_reports_the_superseded_pr_it_would_close(tmp_path):
    gh = gh_with_prs([_tick_pr(785, STALE, mergeable="CONFLICTING")], files={785: BOOKKEEPING})
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh)
    assert not r.aborted and _closes(gh) == []
    assert any("would close" in w and "#785" in w for w in r.warnings)


def test_an_unparseable_pr_list_aborts_closed(tmp_path):
    r = run(git=git_ok(tmp_path), gh=gh_ok(prs="not json"))
    assert r.aborted == "gh pr list failed (cannot see open Jr PRs)"


def test_a_pr_with_an_unreadable_age_is_judged_by_mergeability_alone(tmp_path):
    gh = gh_with_prs([_tick_pr(786, "garbage"), _tick_pr(787, "garbage", mergeable="CONFLICTING")],
                     files={786: BOOKKEEPING, 787: BOOKKEEPING})
    r = run(dry_run=True, git=git_ok(tmp_path), gh=gh)
    assert not r.aborted
    assert [w for w in r.warnings if "would close" in w] == ["would close superseded bookkeeping-only tick PR #787"]



# --- 2026-11-19: mergeability is read until GitHub has computed it ------------------------------------------

def test_the_preflight_listing_is_read_again_while_any_pr_reads_unknown(monkeypatch):
    import chores
    slept = []
    monkeypatch.setattr(chores, "SLEEP", slept.append)
    answers = [json.dumps([{"number": 1, "mergeable": "UNKNOWN"}, {"number": 2, "mergeable": "MERGEABLE"}]),
               json.dumps([{"number": 1, "mergeable": "CONFLICTING"}, {"number": 2, "mergeable": "MERGEABLE"}])]
    calls = []

    def gh(*a):
        calls.append(a)
        return Proc(returncode=0, stdout=answers[min(len(calls), 2) - 1])
    prs = tick._list_open_prs(gh)
    assert [p["mergeable"] for p in prs] == ["CONFLICTING", "MERGEABLE"] and len(calls) == 2 and slept == [chores.SETTLE_WAIT]


def test_a_failed_re_read_keeps_the_first_listing_and_a_failed_first_read_is_none(monkeypatch):
    import chores
    monkeypatch.setattr(chores, "SLEEP", lambda s: None)
    n = {"i": 0}

    def gh(*a):
        n["i"] += 1
        return Proc(returncode=0, stdout=json.dumps([{"number": 1, "mergeable": "UNKNOWN"}])) if n["i"] == 1 else Proc(returncode=1)
    assert tick._list_open_prs(gh) == [{"number": 1, "mergeable": "UNKNOWN"}]
    assert tick._list_open_prs(lambda *a: Proc(returncode=1)) is None


# --- a stale CONFLICTING auto-route tick PR is refreshed, not a halt (2026-11-25) ------------------------------
# Measured: auto-route tick PR #2081 sat behind main under strict protection, conflicted on bookkeeping once the
# next tick merged, and from 17:00Z every tick aborted "a Jr tick PR has been open > 3 h ... needs a human". The
# refresher only ever ran for jr-review PRs, and only after a tick that did NOT abort, so nothing in Jr could
# clear it. Now the preflight hands a stale conflicting PR to the same refresher (its limits unchanged: bot-only
# commits, bookkeeping conflicts only, catalog files byte-identical) before it declares the PR stuck.

def _stale_conflicting(n=2081):
    old = (NOW - timedelta(hours=6)).isoformat().replace("+00:00", "Z")
    return json.dumps([{"number": n, "createdAt": old, "headRefName": "jr/tick-20261125-1100", "mergeable": "CONFLICTING",
                        "headRefOid": "a" * 40, **JR_OWN}])


def test_a_stale_conflicting_auto_pr_that_refreshes_does_not_abort_the_tick(tmp_path):
    calls = []
    def refresher(pr, **kw):
        calls.append((pr["number"], kw.get("any_route")))
        return {"pr": pr["number"], "status": "refreshed", "why": "2 bookkeeping conflict(s)"}
    r = run(git=git_ok(tmp_path), gh=gh_ok(prs=_stale_conflicting()), refresher=refresher)
    assert calls and calls[0] == (2081, True)
    assert not (r.aborted or "").startswith("a Jr tick PR has been open")
    assert any(x.get("pr") == 2081 and x.get("status") == "refreshed" for x in r.refreshed)


def test_a_stale_conflicting_pr_the_refresher_cannot_clear_still_aborts(tmp_path):
    refresher = lambda pr, **kw: {"pr": pr["number"], "status": "skipped", "why": "content conflict: data/x.md"}
    r = run(git=git_ok(tmp_path), gh=gh_ok(prs=_stale_conflicting()), refresher=refresher)
    assert r.aborted.startswith("a Jr tick PR has been open > 3 h: #2081")


# --- backfills are their own PR, owned by jr-data-merge (root-cause plan step 3, 2026-11-26) -----------------------

def _backfill_stage(paths):
    def stage(ctx):
        return tick.StageResult("backfill", paths=paths, summary="filled", produced=len(paths))
    return stage


BOARD = "data/boards/espressif/esp32-devkitc/board.md"


def test_backfilled_boards_leave_the_tick_pr_for_their_own_pr(wt_dir):
    git, gh, got = git_ok(wt_dir, diff=SIGNALS_REFRESH), gh_ok(), []
    r = run(git=git, gh=gh, stages=[_backfill_stage([BOARD]), _stage(["data/firmware/x"])],
            backfill_publisher=lambda root, paths, **kw: got.append((root, list(paths))) or {"pr_url": "https://github.com/o/r/pull/77"})
    assert got == [(wt_dir, [BOARD])]
    adds = [c for c in norm(git) if c[:1] == ("add",)]
    assert adds and all(BOARD not in c for c in adds)                      # the tick PR does not carry it
    assert any("pull/77" in w for w in r.warnings)


def test_a_dry_run_never_publishes_a_backfill_pr(wt_dir):
    got = []
    run(dry_run=True, git=git_ok(wt_dir), gh=gh_ok(), stages=[_backfill_stage([BOARD])],
        backfill_publisher=lambda root, paths, **kw: got.append(paths) or {})
    assert got == []


def test_default_backfill_publisher_waits_while_one_backfill_pr_is_open(monkeypatch, tmp_path):
    from types import SimpleNamespace as P
    gh = lambda *a: P(returncode=0, stdout=json.dumps([{"headRefName": "jr/tick-20261126-0900-bf"}]), stderr="")
    monkeypatch.setattr(tick.publish, "add_worktree", lambda git: pytest.fail("no worktree while one is open"))
    out = tick.default_backfill_publisher(tmp_path, [BOARD], now=NOW, git=None, gh=gh, slug="o/r", protection=None)
    assert "still open" in out["skipped"]


def test_default_backfill_publisher_publishes_owner_labelled_without_the_ledger(monkeypatch, tmp_path):
    from types import SimpleNamespace as P
    (tmp_path / "src" / BOARD).parent.mkdir(parents=True)
    # the ungated field: an editorial one no resolver grounds (it was `images` until 2026-12-04, when its resolver joined)
    (tmp_path / "src" / BOARD).write_text("---\nid: x\nusb_serial: ch340\nprice_tier: low\nsources:\n"
                                           "- field: usb_serial\n  url: https://u\n  verified: '2026-11-27'\n---\n")
    wt2 = P(path=tmp_path / "wt2")
    (wt2.path / BOARD).parent.mkdir(parents=True)
    (wt2.path / BOARD).write_text("---\nid: x\n---\n")                  # main's version of the board
    seen = {}
    monkeypatch.setattr(tick.publish, "add_worktree", lambda git: wt2)
    monkeypatch.setattr(tick.publish, "remove_worktree", lambda wt, git=None: seen.setdefault("removed", wt))
    def fake_publish(wt, paths, subject, body, **kw):
        seen.update(paths=paths, **kw)
        text = (wt.path / BOARD).read_text()                                 # only the gated field went in
        assert "usb_serial: ch340" in text and "price_tier" not in text
        return P(as_dict=lambda: {"pr_url": "https://github.com/o/r/pull/77"})
    monkeypatch.setattr(tick.publish, "publish", fake_publish)
    gh = lambda *a: P(returncode=0, stdout="[]", stderr="")
    out = tick.default_backfill_publisher(tmp_path / "src", [BOARD], now=NOW, git=None, gh=gh, slug="o/r", protection=None)
    assert out["pr_url"].endswith("/77") and seen["removed"] is wt2
    assert seen["paths"] == [BOARD] and seen["include_ledger"] is False and seen["owner_label"] == "jr-data"
    assert seen["auto_merge"] is False and seen["branch"].endswith("-bf")


def test_a_stale_coordinator_owned_data_pr_never_halts_the_tick(tmp_path):
    old = (NOW - timedelta(hours=9)).isoformat().replace("+00:00", "Z")
    prs = json.dumps([{"number": 88, "createdAt": old, "headRefName": "jr/tick-20261126-0300-bf",
                       "labels": [{"name": "jr-data"}], **JR_OWN}])
    r = run(git=git_ok(tmp_path), gh=gh_ok(prs=prs))
    assert not (r.aborted or "").startswith("a Jr tick PR has been open")


def test_a_red_guard_publishes_no_backfill_pr(wt_dir):
    got = []
    r = run(git=git_ok(wt_dir), gh=gh_ok(), stages=[_backfill_stage([BOARD])],
            guard=lambda root: {"ok": False, "output": "✗ board.md: missing source"},
            backfill_publisher=lambda root, paths, **kw: got.append(paths) or {})
    assert got == [] and r.aborted.startswith("guard red")



# --- a held-back AUTO PR belongs to jr-data-merge, not to a person (Jr full-autonomy slice 2 PR C, 2026-11-29) ------
# A content tick PR whose auto-merge was never armed (trust, protection, a switch, deletions) used to go "stuck" after
# 3 h and abort every tick for a person. It is now jr-data-merge's: it closes it at 6 h as a plain re-queue. An
# ARMED stale content PR (its merge is stuck) still aborts and names it.

def test_a_stale_held_back_content_pr_is_left_to_jr_data_merge_and_the_tick_proceeds(wt_dir):
    gh = gh_with_prs([_tick_pr(786, STALE, armed=False)], files={786: ["data/recipes/b__x/recipe.md"]})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert not r.aborted and _closes(gh) == []


def test_a_stale_armed_content_pr_still_aborts_naming_it(wt_dir):
    gh = gh_with_prs([_tick_pr(787, STALE, armed=True)], files={787: ["data/recipes/b__x/recipe.md"]})
    r = run(git=git_ok(wt_dir), gh=gh)
    assert _closes(gh) == [] and "#787" in r.aborted and "needs a human" in r.aborted


def test_the_open_pr_list_reads_auto_merge_state():
    import tick
    calls = []
    def gh(*a):
        calls.append(a)
        return type("P", (), {"returncode": 0, "stdout": "[]"})()
    tick._list_open_prs_once(gh)
    assert "autoMergeRequest" in calls[0][calls[0].index("--json") + 1]
