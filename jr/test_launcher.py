"""jr/launcher.py — the daily demand-work launcher (replaces the runner's jr-daily.sh logic). Real git refs; the
receipt rules themselves (work_record.launchable / launch_state) are tested in test_work_record.py and faked here
so these tests cover only the launcher's flow: main, local branch, remote branch, PR."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import launcher
import work_record

K1, K2, K3, K4 = "a" * 16, "b" * 16, "c" * 16, "d" * 16


def _g(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _commit(clone: Path, states: dict, msg: str):
    p = clone / launcher.RECEIPTS
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"receipts": [{"key": k, "branch": f"jr/research-{k}", "st": s} for k, s in states.items()]}))
    _g(clone, "add", "-A"); _g(clone, "commit", "-qm", msg)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    origin = tmp_path / "o.git"
    _g(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    clone = tmp_path / "c"
    _g(tmp_path, "clone", "-q", str(origin), str(clone))
    _g(clone, "config", "user.email", "t@t"); _g(clone, "config", "user.name", "t")
    _commit(clone, {K1: "free", K2: "busy", K3: "free", K4: "free"}, "main")
    _g(clone, "push", "-q", "origin", "HEAD:main"); _g(clone, "fetch", "-q", "origin")

    def launchable(text):
        rows = json.loads(text)["receipts"]
        return [(r["key"], r["branch"]) for r in rows], []

    def launch_state(text, key, today):
        rows = [r for r in json.loads(text)["receipts"] if r["key"] == key]
        if not rows:
            raise work_record.RecordError("absent")
        return rows[0]["st"]

    monkeypatch.setattr(work_record, "launchable", launchable)
    monkeypatch.setattr(work_record, "launch_state", launch_state)
    monkeypatch.setattr(launcher, "delegate_alive", lambda clone: False, raising=False)   # no detached delegate
    return clone


def gh_with(prs: dict):
    def gh(*a):
        assert "--repo" in a, "the launcher must name the repository (the scheduler starts outside any clone)"
        branch = a[a.index("--head") + 1]
        return json.dumps(prs.get(branch, []))
    return gh


def test_only_free_items_without_a_pr_and_free_on_every_branch_copy_launch(repo):
    _g(repo, "checkout", "-q", "-b", f"jr/research-{K3}", "origin/main")
    _commit(repo, {K3: "busy"}, "local attempt today")                         # local copy says busy
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    _g(repo, "checkout", "-q", "-b", f"jr/research-{K4}", "origin/main")
    _commit(repo, {K4: "exhausted"}, "remote copy exhausted")
    _g(repo, "push", "-q", "origin", f"jr/research-{K4}")
    _g(repo, "checkout", "-q", "--detach", "origin/main"); _g(repo, "branch", "-q", "-D", f"jr/research-{K4}")
    launch, lines = launcher.decide(repo, "2026-11-29", gh_with({}))
    assert launch == [(K1, f"jr/research-{K1}")]
    assert any(l.startswith(f"SKIP {K3}: local branch receipt busy") for l in lines)
    assert any(l.startswith(f"SKIP {K4}: remote branch receipt exhausted") for l in lines)
    assert not any(K2 in l for l in lines)                                       # busy on main: silent, as before


def test_an_existing_pr_or_an_unreadable_gh_skips(repo):
    launch, lines = launcher.decide(repo, "2026-11-29", gh_with({f"jr/research-{K1}": [{"url": "u"}]}))
    assert (K1, f"jr/research-{K1}") not in launch and any(f"SKIP {K1}: 1 PR(s)" in l for l in lines)

    def broken(*a):
        raise RuntimeError("gh down")

    launch, lines = launcher.decide(repo, "2026-11-29", broken)
    assert launch == [] and all("gh pr list failed" in l for l in lines if l.startswith("SKIP") and "receipt" not in l)


def test_unsafe_keys_are_reported_and_never_launched(repo, monkeypatch):
    monkeypatch.setattr(work_record, "launchable", lambda text: ([], ["x;rm jr/research-x;rm"]))
    launch, lines = launcher.decide(repo, "2026-11-29", gh_with({}))
    assert launch == [] and lines == ["SKIP-UNSAFE x;rm jr/research-x;rm"]


def test_the_last_json_of_a_delegate_log_is_its_verdict(tmp_path):
    p = tmp_path / "d.log"
    p.write_text('noise\n{"verdict": "GREEN", "branch": "b"}')
    assert launcher._last_json(p)["verdict"] == "GREEN" and launcher._last_json(tmp_path / "missing") is None


def test_the_task_names_the_launchers_interpreter_so_the_sandbox_runs_with_the_repos_dependencies(repo, monkeypatch):
    """Without PYTHON= the coding lane ran validate.py/work_record.py with its SDK venv (no pyyaml): 2026-12-07."""
    import sys
    import model_lanes
    p = repo / launcher.PROMPT
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# executor prompt\n")
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "prompt")
    _g(repo, "push", "-q", "origin", "HEAD:main"); _g(repo, "fetch", "-q", "origin")
    seen, real = {}, subprocess.run

    def fake_run(argv, *a, **kw):
        if argv[0] == "git":
            return real(argv, *a, **kw)
        seen["task"] = argv[argv.index("--task") + 1]
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps({"verdict": "REFUSED", "reason": "test"}), stderr="")

    monkeypatch.setattr(launcher.subprocess, "run", fake_run)
    out = launcher.run_one(repo, K1, f"jr/research-{K1}", "2026-12-07",
                           {"JR_DELEGATE": "d", "JR_DELEGATE_PYTHON": "/dp"})
    assert out["verdict"] == "REFUSED"
    run_block = seen["task"].split("## This run", 1)[1].splitlines()
    assert f"WORK_KEY={K1}" in run_block and "TODAY=2026-12-07" in run_block
    assert any(line.startswith(f"PYTHON={sys.executable} ") or line == f"PYTHON={sys.executable}" for line in run_block)
    assert model_lanes.task_context(seen["task"])["python"] == sys.executable


def test_an_exhausted_item_prints_the_old_scripts_words(repo, monkeypatch):
    real = work_record.launch_state
    monkeypatch.setattr(work_record, "launch_state", lambda text, key, today: "exhausted" if key == K1 else real(text, key, today))
    launch, lines = launcher.decide(repo, "2026-11-29", gh_with({}))
    assert (K1, f"jr/research-{K1}") not in launch
    assert f"EXHAUSTED {K1}: past its research window on main; needs a human settle or work_record.py retry" in lines


def _rearm_on_main(repo, stale_branch: str | None = None, push_stale: bool = False):
    """Main says K1 exhausted, a branch is cut there (the delegate failed before any commit), then a person re-arms
    K1 on main (work_record.py retry): the branch's tip is an ancestor of origin/main and carries the old receipt."""
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    _commit(repo, {K1: "exhausted", K2: "busy", K3: "free", K4: "free"}, "main: K1 exhausted")
    _g(repo, "push", "-q", "origin", "HEAD:main")
    if stale_branch:
        _g(repo, "branch", "-q", stale_branch, "HEAD")
        if push_stale:
            _g(repo, "push", "-q", "origin", stale_branch)
            _g(repo, "branch", "-q", "-D", stale_branch)
    _commit(repo, {K1: "free", K2: "busy", K3: "free", K4: "free"}, "main: K1 re-armed")
    _g(repo, "push", "-q", "origin", "HEAD:main"); _g(repo, "fetch", "-q", "origin")
    _g(repo, "checkout", "-q", "--detach", "origin/main")


def test_a_stale_local_branch_behind_main_is_dropped_and_a_rearmed_item_launches(repo):
    b = f"jr/research-{K1}"
    _rearm_on_main(repo, stale_branch=b)
    tip = _g(repo, "rev-parse", f"refs/heads/{b}")
    launch, lines = launcher.decide(repo, "2026-12-07", gh_with({}))
    assert (K1, b) in launch
    assert f"DROP {K1}: stale local branch {tip[:8]} is behind main, no work" in lines
    assert not any(l.startswith(f"SKIP {K1}") for l in lines)
    assert _g(repo, "branch", "--list", b) == ""                                # deleted: a retry needs no hand cleanup


def test_a_dry_run_reports_the_drop_keeps_the_branch_and_still_lists_the_item(repo):
    b = f"jr/research-{K1}"
    _rearm_on_main(repo, stale_branch=b)
    tip = _g(repo, "rev-parse", f"refs/heads/{b}")
    launch, lines = launcher.decide(repo, "2026-12-07", gh_with({}), dry_run=True)
    assert (K1, b) in launch
    assert f"DROP {K1}: stale local branch {tip[:8]} is behind main, no work (dry-run: kept)" in lines
    assert _g(repo, "branch", "--list", b) != ""


def test_a_local_branch_with_work_beyond_main_keeps_its_exhausted_receipt(repo):
    b = f"jr/research-{K1}"
    _rearm_on_main(repo)
    _g(repo, "checkout", "-q", "-b", b, "origin/main")
    _commit(repo, {K1: "exhausted"}, "work beyond main")
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    launch, lines = launcher.decide(repo, "2026-12-07", gh_with({}))
    assert (K1, b) not in launch
    assert any(l.startswith(f"SKIP {K1}: local branch receipt exhausted") for l in lines)
    assert not any(l.startswith(f"DROP {K1}") for l in lines)
    assert _g(repo, "branch", "--list", b) != ""


def test_a_remote_branch_behind_main_carries_no_work_and_its_old_receipt_is_ignored(repo):
    b = f"jr/research-{K1}"
    _rearm_on_main(repo, stale_branch=b, push_stale=True)
    launch, lines = launcher.decide(repo, "2026-12-07", gh_with({}))
    assert (K1, b) in launch
    assert not any(l.startswith(f"SKIP {K1}") for l in lines)
    assert _g(repo, "ls-remote", "--heads", "origin", b) != ""                   # the remote branch is never deleted


IDENT = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")


def _isolated_git_config(monkeypatch):
    """Only the clone's own config counts (the machine's global identity must not leak into these tests)."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k in IDENT:
        monkeypatch.delenv(k, raising=False)


def _fake_delegate(monkeypatch, on_delegate=None, verdict=None):
    """subprocess.run with real git; the delegate (argv with --task) and the relay are fakes. Returns the calls seen."""
    seen, real = {"delegate": []}, subprocess.run

    def fake_run(argv, *a, **kw):
        if argv[0] == "git":
            return real(argv, *a, **kw)
        if "--task" in argv:
            seen["delegate"].append(dict(kw.get("env") or {}))
            if on_delegate:
                on_delegate()
            out = verdict or {"verdict": "REFUSED", "reason": "test"}
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(out), stderr="")
        seen["relay"] = argv
        return subprocess.CompletedProcess(argv, 0, stdout="relay: nothing to do\n", stderr="")

    monkeypatch.setattr(launcher.subprocess, "run", fake_run)
    return seen


ENV = {"JR_DELEGATE": "d", "JR_DELEGATE_PYTHON": "/dp"}


def _with_prompt(repo):
    p = repo / launcher.PROMPT
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# executor prompt\n")
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "prompt")
    _g(repo, "push", "-q", "origin", "HEAD:main"); _g(repo, "fetch", "-q", "origin")


def test_the_delegate_gets_the_exec_clones_git_identity_and_an_operator_value_wins(repo, monkeypatch):
    """The sandbox clears the env and hides ~/.gitconfig: without these, the lane's commit failed (2026-12-07 11:29Z)."""
    _isolated_git_config(monkeypatch)
    _with_prompt(repo)
    _g(repo, "config", "user.name", "Jr Clone"); _g(repo, "config", "user.email", "jr@clone.test")
    seen = _fake_delegate(monkeypatch)
    launcher.run_one(repo, K1, f"jr/research-{K1}", "2026-12-07", ENV)
    env = seen["delegate"][0]
    assert [env.get(k) for k in IDENT] == ["Jr Clone", "jr@clone.test", "Jr Clone", "jr@clone.test"]

    monkeypatch.setenv("GIT_AUTHOR_NAME", "Operator")
    launcher.run_one(repo, K1, f"jr/research-{K1}", "2026-12-07", ENV)
    assert seen["delegate"][1]["GIT_AUTHOR_NAME"] == "Operator"
    assert seen["delegate"][1]["GIT_COMMITTER_NAME"] == "Jr Clone"


def test_a_clone_without_a_git_identity_skips_before_any_provider_run(repo, monkeypatch):
    _isolated_git_config(monkeypatch)
    _with_prompt(repo)
    _g(repo, "config", "--unset", "user.name")
    seen = _fake_delegate(monkeypatch)
    out = launcher.run_one(repo, K1, f"jr/research-{K1}", "2026-12-07", ENV)
    assert out["line"] == f"SKIP {K1}: the exec clone has no git identity (user.name/user.email)"
    assert seen["delegate"] == []


def test_uncommitted_leftovers_of_a_failed_run_never_survive_it(repo, monkeypatch, tmp_path):
    """The lane staged its `attempt` stamp, the commit failed, and the clone stayed dirty: the next checkout of a main
    that changed the same file refused (2026-12-07). Committed work on the branch is never touched."""
    _isolated_git_config(monkeypatch)
    _with_prompt(repo)
    other = tmp_path / "other"
    _g(tmp_path, "clone", "-q", _g(repo, "remote", "get-url", "origin"), str(other))
    _g(other, "config", "user.email", "o@o"); _g(other, "config", "user.name", "o")
    log = tmp_path / "delegate.log"
    log.write_text('{"verdict": "FAIL"}')

    def leave_a_staged_stamp_while_main_moves():
        _commit(other, {K1: "free", K2: "busy", K3: "free", K4: "busy"}, "main moves on the receipts")
        _g(other, "push", "-q", "origin", "HEAD:main")
        (repo / launcher.RECEIPTS).write_text('{"receipts": [], "last_attempt_on": "2026-12-07"}')
        _g(repo, "add", launcher.RECEIPTS)
        (repo / "scratch.txt").write_text("untracked leftover")
        _g(repo, "fetch", "-q", "origin")

    _fake_delegate(monkeypatch, leave_a_staged_stamp_while_main_moves,
                   {"verdict": "LAUNCHED", "pid": None, "log": str(log)})
    out = launcher.run_one(repo, K1, f"jr/research-{K1}", "2026-12-07", ENV)
    assert out["verdict"] == "FAIL"
    assert _g(repo, "status", "--porcelain") == ""
    assert _g(repo, "rev-parse", "HEAD") == _g(repo, "rev-parse", "origin/main")


def _alive_answers(monkeypatch, *answers):
    """delegate_alive(clone) answers in order: the check before the run, then the one after the delegate returns.
    Every call names the exec clone (a delegate elsewhere is not this clone's)."""
    it = iter(answers)

    def alive(clone):
        assert Path(clone).name == "c", f"delegate_alive asked about {clone}, not the exec clone"
        return next(it)

    monkeypatch.setattr(launcher, "delegate_alive", alive, raising=False)


def test_a_delegate_still_alive_after_the_lane_returns_keeps_its_tree_and_no_relay_runs(repo, monkeypatch, tmp_path):
    """The Claude fallback delegate runs detached and outlives the lane (2026-12-07 12:10Z): cleaning or detaching
    then would pull the tree from under a working delegate."""
    _isolated_git_config(monkeypatch)
    _with_prompt(repo)
    b = f"jr/research-{K1}"
    log = tmp_path / "delegate.log"
    log.write_text('{"verdict": "FAIL"}')

    def delegate_starts_working():
        _g(repo, "checkout", "-q", "-b", b)
        (repo / "work-in-progress.txt").write_text("the delegate is writing this")

    _alive_answers(monkeypatch, False, True)
    seen = _fake_delegate(monkeypatch, delegate_starts_working, {"verdict": "LAUNCHED", "pid": None, "log": str(log)})
    out = launcher.run_one(repo, K1, b, "2026-12-07", ENV)
    assert out == {"key": K1, "verdict": "FAIL", "delegate": "still running"}
    assert (repo / "work-in-progress.txt").exists()
    assert _g(repo, "symbolic-ref", "--short", "HEAD") == b                       # no detach
    assert "relay" not in seen


def test_a_delegate_alive_before_the_run_skips_the_item_and_touches_nothing(repo, monkeypatch):
    _isolated_git_config(monkeypatch)
    _with_prompt(repo)
    (repo / "work-in-progress.txt").write_text("an earlier delegate is writing this")
    _alive_answers(monkeypatch, True)
    seen = _fake_delegate(monkeypatch)
    out = launcher.run_one(repo, K1, f"jr/research-{K1}", "2026-12-07", ENV)
    assert out["line"] == f"SKIP {K1}: the coding delegate is still running"
    assert seen["delegate"] == [] and "relay" not in seen
    assert (repo / "work-in-progress.txt").exists()


def test_with_no_delegate_alive_the_run_cleans_detaches_and_relays(repo, monkeypatch, tmp_path):
    _isolated_git_config(monkeypatch)
    _with_prompt(repo)
    log = tmp_path / "delegate.log"
    log.write_text('{"verdict": "PASS"}')

    def delegate_leaves_a_file():
        (repo / "leftover.txt").write_text("x")

    _alive_answers(monkeypatch, False, False)
    seen = _fake_delegate(monkeypatch, delegate_leaves_a_file, {"verdict": "LAUNCHED", "pid": None, "log": str(log)})
    out = launcher.run_one(repo, K1, f"jr/research-{K1}", "2026-12-07", ENV)
    assert out["verdict"] == "PASS" and "relay" in seen
    assert _g(repo, "status", "--porcelain") == ""
    assert _g(repo, "rev-parse", "HEAD") == _g(repo, "rev-parse", "origin/main")


def test_a_launcher_run_that_starts_with_a_live_delegate_defers_before_touching_the_clone(repo, monkeypatch, capsys):
    b = f"jr/research-{K1}"
    _g(repo, "checkout", "-q", "-b", b, "origin/main")                         # the delegate's branch, no commit yet
    monkeypatch.setenv("JR_EXEC_CLONE", str(repo))
    _alive_answers(monkeypatch, True)
    assert launcher.main(["--dry-run", "--today", "2026-12-07"]) == 0
    assert "defer: the coding delegate is still running" in capsys.readouterr().out
    assert _g(repo, "symbolic-ref", "--short", "HEAD") == b                       # no detach, no DROP of its branch
    assert _g(repo, "branch", "--list", b) != ""


def test_the_final_detach_waits_for_a_delegate_that_outlived_its_lane(repo, monkeypatch):
    b = f"jr/research-{K1}"
    for k in ("JR_EXEC_CLONE", "JR_DELEGATE", "JR_DELEGATE_PYTHON"):
        monkeypatch.setenv(k, str(repo) if k == "JR_EXEC_CLONE" else "x")
    monkeypatch.setattr(launcher, "decide", lambda *a, **kw: ([(K1, b)], []))

    def run_one(clone, key, branch, today, env):
        _g(clone, "checkout", "-q", "-b", branch, "origin/main")
        return {"key": key, "verdict": "FAIL", "delegate": "still running"}

    monkeypatch.setattr(launcher, "run_one", run_one)
    _alive_answers(monkeypatch, False, True)                                     # at start; at the final detach
    assert launcher.main(["--today", "2026-12-07"]) == 0
    assert _g(repo, "symbolic-ref", "--short", "HEAD") == b


def test_the_launcher_uses_the_relays_one_helper_and_runs_no_pgrep_of_its_own():
    import relay
    src = Path(launcher.__file__).read_text()
    assert launcher.delegate_alive is relay.delegate_alive and "pgrep" not in src.split('"""', 2)[2]



def test_the_launcher_runs_demand_work_on_the_research_lane(tmp_path):
    """Research work needs the web; the OpenAI sandbox has none by design, so the launcher (demand work only) asks
    for the research lane: Claude first (owner, 2026-12-13)."""
    argv = launcher.delegate_argv({"JR_DELEGATE": "d", "JR_DELEGATE_PYTHON": "/dp"}, tmp_path, "jr/research-x",
                                  "2026-12-13", "pam-63e3", "T")
    ours = argv[:argv.index("--")]
    assert ours[ours.index("--lane") + 1] == "research"
    assert argv[argv.index("--") + 1:] == ["--repo", str(tmp_path), "--branch", "jr/research-x", "--background",
                                           "--message", "jr-daily executor 2026-12-13 pam-63e3", "--task", "T"]


# After the items, the launcher keeps relaying (2026-12-15 [REAL]: the last relay pass ran at 16:35Z, the batch's
# first merge, #2853, landed at 16:37:56Z and conflicted #2854 in the demand pair, and no relay ran again until the
# next launch; #2819 and #2821 had waited the same way since Dec 14). Each merge conflicts the day's other PRs, and
# only a relay pass refreshes them (R8).

def _passes(summaries, alive=None):
    seen = {"sleeps": [], "relays": 0, "lines": []}
    answers = iter(summaries)

    def relay(clone):
        assert Path(clone).name == "c"
        seen["relays"] += 1
        return next(answers)

    def alive_at(clone):
        return bool(alive and alive(seen["relays"]))

    return seen, relay, alive_at


def test_after_its_items_the_launcher_relays_every_15_minutes_until_two_passes_in_a_row_move_nothing(monkeypatch):
    moving, still = {"relayed": 0, "ready": 0, "refreshed": 2, "defer": 5}, {"relayed": 0, "ready": 0, "refreshed": 0}
    seen, relay, alive = _passes([moving, still, {**still, "ready": 1}, still, still, moving])
    monkeypatch.setattr(launcher, "delegate_alive", alive)
    launcher.relay_passes(Path("c"), say=seen["lines"].append, sleep=seen["sleeps"].append, relay=relay)
    assert seen["relays"] == 5 and seen["sleeps"] == [15 * 60] * 5
    assert len(seen["lines"]) == 5 and seen["lines"][0].startswith("relay pass 1: ") and '"refreshed": 2' in seen["lines"][0]


def test_the_relay_passes_end_after_ten_even_while_every_pass_moves(monkeypatch):
    seen, relay, alive = _passes([{"refreshed": 1}] * 12)
    monkeypatch.setattr(launcher, "delegate_alive", alive)
    launcher.relay_passes(Path("c"), say=seen["lines"].append, sleep=seen["sleeps"].append, relay=relay)
    assert seen["relays"] == 10 and len(seen["sleeps"]) == 10


def test_a_delegate_alive_before_a_pass_ends_the_passes_without_relaying(monkeypatch):
    seen, relay, alive = _passes([{"refreshed": 1}] * 3, alive=lambda relays_so_far: relays_so_far >= 1)
    monkeypatch.setattr(launcher, "delegate_alive", alive)
    launcher.relay_passes(Path("c"), say=seen["lines"].append, sleep=seen["sleeps"].append, relay=relay)
    assert seen["relays"] == 1 and seen["lines"][-1] == "relay pass 2: defer, the coding delegate is alive"


def test_an_unreadable_relay_summary_moves_nothing(monkeypatch):
    seen, relay, alive = _passes([None, None, {"refreshed": 1}])
    monkeypatch.setattr(launcher, "delegate_alive", alive)
    launcher.relay_passes(Path("c"), say=seen["lines"].append, sleep=seen["sleeps"].append, relay=relay)
    assert seen["relays"] == 2 and seen["lines"][0] == "relay pass 1: null"


def test_a_relay_pass_is_main_s_relay_in_the_exec_clone_and_reads_its_summary_line(tmp_path):
    clone = tmp_path / "c"
    (clone / "jr").mkdir(parents=True)
    (clone / "jr" / "relay.py").write_text(
        "import json, sys\n"
        "assert sys.argv[1:] == ['--clone', %r]\n"
        "print(json.dumps({'key': 'k', 'action': 'refreshed'}))\n"
        "print(json.dumps({'summary': {'relayed': 0, 'refreshed': 1}}))\n" % str(clone))
    assert launcher._relay_pass(clone) == {"relayed": 0, "refreshed": 1}
    (clone / "jr" / "relay.py").write_text("print('{\"action\": \"defer\", \"reason\": \"x\"}')\n")
    assert launcher._relay_pass(clone) is None


@pytest.mark.parametrize("items", [[], [(K1, f"jr/research-{K1}")]])
def test_the_launcher_starts_its_relay_passes_after_its_items_and_on_a_day_with_none(repo, monkeypatch, items):
    for k in ("JR_EXEC_CLONE", "JR_DELEGATE", "JR_DELEGATE_PYTHON"):
        monkeypatch.setenv(k, str(repo) if k == "JR_EXEC_CLONE" else "x")
    monkeypatch.setattr(launcher, "decide", lambda *a, **kw: (list(items), []))
    order = []
    monkeypatch.setattr(launcher, "run_one", lambda clone, key, *a: order.append(("run", key)) or {"key": key})
    monkeypatch.setattr(launcher, "start_passes", lambda clone, **kw: order.append(("passes", Path(clone))) or 4242)
    monkeypatch.setattr(launcher, "relay_passes", lambda *a, **kw: pytest.fail("the entry point itself relayed"))
    assert launcher.main(["--today", "2026-12-15"]) == 0
    assert order == [("run", k) for k, _ in items] + [("passes", repo)]


def test_each_line_reaches_the_log_when_it_is_printed(repo, monkeypatch):
    """2026-12-16: the daily log is a file, so stdout was block-buffered and the log held 2 lines for the first 1.5 h
    of a launch. Every line must be in the file before the next item starts."""
    import io
    import sys
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="utf-8", line_buffering=False))
    for k in ("JR_EXEC_CLONE", "JR_DELEGATE", "JR_DELEGATE_PYTHON"):
        monkeypatch.setenv(k, str(repo) if k == "JR_EXEC_CLONE" else "x")
    monkeypatch.setattr(launcher, "decide", lambda *a, **kw: ([("k1", "jr/research-k1")], ["eligible:", "k1 jr/research-k1"]))
    seen = []
    monkeypatch.setattr(launcher, "run_one", lambda clone, key, *a: seen.append(raw.getvalue().decode()) or {"key": key})
    monkeypatch.setattr(launcher, "start_passes", lambda clone, **kw: 4242)
    assert launcher.main(["--today", "2026-12-16"]) == 0
    assert "k1 jr/research-k1" in seen[0]


def test_a_dry_run_never_relays(repo, monkeypatch):
    monkeypatch.setenv("JR_EXEC_CLONE", str(repo))
    monkeypatch.setattr(launcher, "decide", lambda *a, **kw: ([], []))
    monkeypatch.setattr(launcher, "start_passes", lambda clone, **kw: pytest.fail("a dry run relayed"))
    assert launcher.main(["--dry-run", "--today", "2026-12-15"]) == 0


def test_the_passes_run_in_their_own_session_outside_the_entry_points_unit_and_lock(tmp_path, monkeypatch):
    # review BLOCK of #2859: the daily unit (ops/runner/jobs.json) is a oneshot with TimeoutStartSec=30min and wraps
    # this entry point in `flock -n -E 75 jr-delegate.lock`. The passes are a detached child, like the delegate: the
    # entry point exits after starting them (KillMode=process lets the child run on), and the child gets fds 0-2
    # only, so flock(1)'s inherited lock fd stays with the entry point and closes when it exits.
    calls = []

    class P:
        pid = 4242

    monkeypatch.setattr(launcher.subprocess, "Popen", lambda argv, **kw: calls.append((argv, kw)) or P())
    assert launcher.start_passes(tmp_path / "c") == 4242
    (argv, kw), = calls
    assert argv == [launcher.sys.executable, str(Path(launcher.__file__).resolve()), "--relay-passes"]
    assert kw["start_new_session"] is True and kw.get("close_fds", True) is True
    assert kw["stdin"] is launcher.subprocess.DEVNULL and kw["env"]["JR_EXEC_CLONE"] == str(tmp_path / "c")


def test_a_lock_fd_the_entry_point_inherited_never_reaches_the_passes(tmp_path):
    import os
    opened = os.open(tmp_path / "jr-delegate.lock", os.O_CREAT | os.O_RDWR)
    held = os.dup2(opened, 77, inheritable=True)                     # as flock(1) hands its fd to the command; high,
    os.close(opened)                                                 # so no fd the child opens itself can reuse it
    probe = tmp_path / "probe.py"
    out = tmp_path / "fd.txt"
    probe.write_text("import os, sys\n"
                     f"try:\n    os.fstat({held}); r = 'open'\nexcept OSError:\n    r = 'closed'\n"
                     f"open({str(out)!r}, 'w').write(r)\n")
    try:
        p = launcher.start_passes(tmp_path / "c", script=probe)
        for _ in range(100):
            if out.exists() and out.read_text():
                break
            import time
            time.sleep(0.05)
    finally:
        os.close(held)
    assert p and out.read_text() == "closed"


def test_relay_passes_mode_relays_and_decides_nothing(repo, monkeypatch):
    monkeypatch.setenv("JR_EXEC_CLONE", str(repo))
    seen = []
    monkeypatch.setattr(launcher, "relay_passes", lambda clone, **kw: seen.append(Path(clone)))
    monkeypatch.setattr(launcher, "decide", lambda *a, **kw: pytest.fail("the passes decided"))
    assert launcher.main(["--relay-passes"]) == 0
    assert seen == [repo]
