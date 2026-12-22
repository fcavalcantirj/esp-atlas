"""jr/relay.py — the deterministic demand-work relay (replaces the runner's agent-prompt RELAY v5). Real git: a
bare origin and a clone in tmp; gh, the sandboxed checks and the link write are fakes."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import relay
import research_work as rw

RPROV = {"vendor": "adafruit", "field": "dimensions_mm", "missing": 1, "records": 1, "boards": ["feather"],
         "report_date": "2026-11-27"}
QPROV = {"record": "data/boards/adafruit/feather/board.md", "id": "feather", "report_date": "2026-11-27",
         "quotes": ["q"], "urls": []}
RKEY, QKEY, SKEY = rw.resolver_key(RPROV), rw.quote_key(QPROV), rw.work_key("esp32 c6 devkit", "2026-11-27")
# The queue candidate of each key as work_record.py adopt/validate leave it on the work branch.
CANDIDATES = {RKEY: {"source": rw.SOURCE_RESOLVER, "term": rw.resolver_term(RPROV), "resolver": RPROV},
              QKEY: {"source": rw.SOURCE_QUOTE, "term": rw.quote_term(QPROV), "quote": QPROV},
              SKEY: {"source": "gsc_query", "term": "esp32 c6 devkit", "first_seen": "2026-11-27"}}
SLUG = "o/r"


def _g(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _write(root: Path, rel: str, text: str):
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)


def _receipts(rows):
    return json.dumps({"version": 1, "receipts": rows}, indent=1)


def _row(key, source, **extra):
    """A receipt as demand_broker reserves it: phase 'research' until work_record.py link (R7) writes 'author'."""
    return {"key": key, "branch": rw.branch_for(key), "state": "reserved", "source": source, "phase": "research", **extra}


def _candidate(key, status="validated"):
    c = CANDIDATES[key]
    v = {"identity_verified": True, "term_key": rw.term_key(c["term"]), "validated_by": "t", "verified_on": "2026-11-28",
         "primary_sources": ["https://example.com/doc"], "expected_ids": ["feather"], "forbidden_ids": []}
    return {**c, "status": status, **({"validation": v} if status != "new" else {})}


@pytest.fixture
def repo(tmp_path):
    origin = tmp_path / "origin.git"
    _g(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    clone = tmp_path / "clone"
    _g(tmp_path, "clone", "-q", str(origin), str(clone))
    _g(clone, "config", "user.email", "t@t"); _g(clone, "config", "user.name", "t")
    _write(clone, relay.RECEIPTS, _receipts([]))
    _write(clone, "data/boards/adafruit/feather/board.md", "---\nid: feather\nname: Feather\n---\n")
    _g(clone, "add", "-A"); _g(clone, "commit", "-qm", "base"); _g(clone, "push", "-q", "origin", "HEAD:main")
    _g(clone, "fetch", "-q", "origin")
    return clone


def _branch(clone, key, files: dict, receipt: dict, candidate: dict | None = None):
    """A work branch as the executor prompt has the delegate make it: its own files in one commit, the demand pair
    in a `chore(demand):` commit of its own (the demand guard's R6, which the relay runs before it pushes)."""
    _g(clone, "checkout", "-q", "-b", rw.branch_for(key), "origin/main")
    if files:
        for rel, text in files.items():
            _write(clone, rel, text)
        _g(clone, "add", "-A"); _g(clone, "commit", "-qm", f"work {key}")
    _write(clone, relay.RECEIPTS, _receipts([receipt]))
    _write(clone, relay.QUEUE, json.dumps({"version": 1, "candidates": {key: candidate or _candidate(key)}}, indent=1))
    _g(clone, "add", "-A"); _g(clone, "commit", "-qm", f"chore(demand): validate {key}")
    _g(clone, "checkout", "-q", "--detach", "origin/main")


class FakeGh:
    def __init__(self, existing=()):
        self.calls, self.existing = [], list(existing)

    def __call__(self, *a):
        self.calls.append(a)
        if a[:2] == ("pr", "list"):
            return json.dumps(self.existing)
        if a[:2] == ("pr", "create"):
            return "https://github.com/o/r/pull/77"
        return ""


def _relay(clone, key, gh=None, **kw):
    return relay.relay_branch(clone, key, repo_slug=SLUG, today="2026-11-29", gh=gh or FakeGh(),
                              checks=lambda wt, today: None, **kw)


RES = {"resolver": {"vendor": "adafruit", "field": "dimensions_mm"}}


def test_a_resolver_branch_of_the_right_shape_is_relayed_with_its_title(repo):
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "x = 1\n", "jr/test_vendor_adafruit_dimensions_mm.py": "\n"},
            _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    r = _relay(repo, RKEY, dry_run=True)
    assert r["action"] == "would relay" and r["kind"] == "resolver"
    assert r["title"] == f"feat(jr): adafruit dimensions_mm extractor (demand work {RKEY})"


@pytest.mark.parametrize("path", ["scripts/code_canary.py", ".github/workflows/x.yml", "jr/autonomy.json",
                                  "jr/gated_fields.json", "apps/web/app/page.tsx", "data/boards/adafruit/feather/board.md"])
def test_a_resolver_branch_outside_its_shape_or_on_a_human_only_path_is_deferred(repo, path):
    _branch(repo, RKEY, {path: "changed\n", "jr/test_vendor_adafruit_dimensions_mm.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    with pytest.raises(relay.Defer, match="human-only|outside the resolver"):
        _relay(repo, RKEY, dry_run=True)


def test_a_board_branch_takes_the_added_boards_name_and_nothing_else(repo):
    _branch(repo, SKEY, {"data/boards/espressif/esp32-c6-devkitc-1/board.md": "---\nid: esp32-c6-devkitc-1\nname: ESP32-C6-DevKitC-1\n---\n"},
            _row(SKEY, "gsc_query"))
    r = _relay(repo, SKEY, dry_run=True)
    assert r["title"] == f"feat(catalog): ESP32-C6-DevKitC-1 (demand work {SKEY})"


def test_a_board_branch_that_edits_an_existing_record_is_deferred(repo):
    _branch(repo, SKEY, {"data/boards/adafruit/feather/board.md": "---\nid: feather\nname: Feather 2\n---\n"}, _row(SKEY, "gsc_query"))
    with pytest.raises(relay.Defer, match="outside the board"):
        _relay(repo, SKEY, dry_run=True)


def test_a_hygiene_branch_may_modify_only_its_quoted_record(repo):
    q = {"quote": {"id": "feather", "record": "data/boards/adafruit/feather/board.md"}}
    _branch(repo, QKEY, {"data/boards/adafruit/feather/board.md": "---\nid: feather\nname: Feather\nnotes: x\n---\n"},
            _row(QKEY, rw.SOURCE_QUOTE, **q))
    assert _relay(repo, QKEY, dry_run=True)["title"] == f"fix(catalog): feather quotes (demand work {QKEY})"


QUOTE = {"quote": {"id": "feather", "record": "data/boards/adafruit/feather/board.md"}}


def _quote_link(wt, key, url, today):
    _write(wt, relay.RECEIPTS, _receipts([_row(key, rw.SOURCE_QUOTE, pr_url=url, **QUOTE)]))


def _hygiene_branch(clone, *, mixed: bool):
    """A quote-fix branch: the attempt stamp, then the record fix and the delegate's `validate` write, either in ONE
    commit titled `fix(catalog):` (#2980's shape, 2026-12-19) or apart, the pair in its own `chore(demand):` commit."""
    q = {"quote": {"id": "feather", "record": "data/boards/adafruit/feather/board.md"}}
    _g(clone, "checkout", "-q", "-b", rw.branch_for(QKEY), "origin/main")
    _write(clone, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE, **q)]))
    _g(clone, "add", "-A"); _g(clone, "commit", "-qm", f"chore(demand): attempt {QKEY} on 2026-11-29")
    _write(clone, "data/boards/adafruit/feather/board.md", "---\nid: feather\nname: Feather\nnotes: x\n---\n")
    if not mixed:
        _g(clone, "add", "-A"); _g(clone, "commit", "-qm", "fix(catalog): feather quotes match cited pages")
    _write(clone, relay.QUEUE, json.dumps({"version": 1, "candidates": {QKEY: _candidate(QKEY)}}, indent=1))
    _g(clone, "add", "-A")
    _g(clone, "commit", "-qm", "fix(catalog): feather quotes match cited pages" if mixed else f"chore(demand): validate {QKEY}")
    _g(clone, "checkout", "-q", "--detach", "origin/main")


@pytest.mark.parametrize("dry_run", [True, False])
def test_a_branch_whose_demand_write_rides_in_another_commit_is_never_pushed(repo, dry_run):
    # 2026-12-19, #2980: the relay opened it, the demand guard's R6 refused it, and no machine path ever closes such a
    # PR; the relay now runs that rule first and defers with the guard's own words
    _hygiene_branch(repo, mixed=True)
    gh = FakeGh()
    with pytest.raises(relay.Defer, match=r"R6 commit\(s\) touching docs/demand without the chore\(demand\): subject: "
                                          r"\['fix\(catalog\): feather quotes match cited pages'\]"):
        _relay(repo, QKEY, gh=gh, dry_run=dry_run, link=_quote_link)
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{rw.branch_for(QKEY)}") == ""
    assert not [c for c in gh.calls if c[:2] == ("pr", "create")]


def _mixed_under_a_chore_subject(clone):
    """The record fix and the `validate` write in ONE commit titled `chore(demand):`."""
    _hygiene_branch(clone, mixed=True)
    _g(clone, "checkout", "-q", rw.branch_for(QKEY))
    _g(clone, "commit", "-q", "--amend", "-m", f"chore(demand): validate {QKEY}")
    _g(clone, "checkout", "-q", "--detach", "origin/main")


def test_a_mixed_commit_under_a_chore_subject_is_relayed_because_the_guard_passes_it(repo):
    # R3 holds the guard's R6 exactly and nothing more (review of #3051, 2026-12-21): R6 judges the subject, the guard's
    # R1-R5 judge what the PR changes, and a PR that passes them merges. Keeping a commit to docs/demand/ alone is the
    # executor prompt's instruction, not a reason to hold work the guard would merge.
    _mixed_under_a_chore_subject(repo)
    assert _relay(repo, QKEY, dry_run=True, link=_quote_link)["action"] == "would relay"


def test_the_same_work_in_its_own_commits_is_relayed(repo):
    _hygiene_branch(repo, mixed=False)
    gh = FakeGh()
    r = _relay(repo, QKEY, gh=gh, link=_quote_link)
    assert r["action"] == "relayed" and len([c for c in gh.calls if c[:2] == ("pr", "create")]) == 1


def test_an_existing_pr_or_a_rewritten_remote_defers(repo):
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    with pytest.raises(relay.Defer, match="already exists"):
        _relay(repo, RKEY, gh=FakeGh(existing=[{"number": 1}]), dry_run=True)
    _g(repo, "push", "-q", "origin", f"origin/main:refs/heads/{rw.branch_for(RKEY)}")   # remote = main: an ancestor, fine
    assert _relay(repo, RKEY, dry_run=True)["action"] == "would relay"
    _write(repo, "other.txt", "x"); _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "elsewhere")
    _g(repo, "push", "-q", "-f", "origin", f"HEAD:refs/heads/{rw.branch_for(RKEY)}")        # remote not an ancestor
    with pytest.raises(relay.Defer, match="rewrite"):
        _relay(repo, RKEY, dry_run=True)


def test_an_existing_draft_resolver_pr_is_marked_ready_once(repo):
    # 2026-12-06 [REAL]: the operator's delegate opened #2539 itself as a draft; the relay found it existing and did
    # nothing, and the agent reviewer never looks at drafts, so a resolver PR waited 17 h with no verdict
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    gh = FakeGh(existing=[{"number": 2539, "isDraft": True, "state": "OPEN"}])
    r = _relay(repo, RKEY, gh=gh)
    assert r["action"] == "ready" and r["pr"] == 2539
    assert [c for c in gh.calls if c[:2] == ("pr", "ready")] == [("pr", "ready", "2539", "--repo", SLUG)]
    assert not [c for c in gh.calls if c[:2] == ("pr", "create")]
    assert not _g(repo, "ls-remote", "origin", f"refs/heads/{rw.branch_for(RKEY)}")         # nothing pushed


def test_an_existing_draft_board_pr_stays_a_draft(repo):
    # board and hygiene PRs stay drafts: the demand canary's D6 marks them ready itself once its gates pass
    _branch(repo, SKEY, {"data/boards/espressif/esp32-c6-devkitc-1/board.md": "---\nid: esp32-c6-devkitc-1\nname: X\n---\n"},
            _row(SKEY, "gsc_query"))
    gh = FakeGh(existing=[{"number": 9, "isDraft": True, "state": "OPEN"}])
    with pytest.raises(relay.Defer, match="already exists"):
        _relay(repo, SKEY, gh=gh)
    assert not [c for c in gh.calls if c[:2] == ("pr", "ready")]


@pytest.mark.parametrize("pr", [{"number": 3, "isDraft": False, "state": "OPEN"},
                                {"number": 3, "isDraft": True, "state": "CLOSED"},
                                {"number": 3, "isDraft": False, "state": "MERGED"}])
def test_a_resolver_pr_that_is_not_an_open_draft_is_left_as_it_is(repo, pr):
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    gh = FakeGh(existing=[pr])
    with pytest.raises(relay.Defer, match="already exists"):
        _relay(repo, RKEY, gh=gh)
    assert not [c for c in gh.calls if c[:2] == ("pr", "ready")]


def test_a_full_relay_pushes_tip_opens_one_ready_resolver_pr_and_links_it(repo):
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    tip = _g(repo, "rev-parse", f"refs/heads/{rw.branch_for(RKEY)}")
    gh = FakeGh()

    def link(wt, key, url, today):
        _write(wt, relay.RECEIPTS, _receipts([_row(key, rw.SOURCE_RESOLVER, pr_url=url, **RES)]))

    r = _relay(repo, RKEY, gh=gh, link=link)
    create = [c for c in gh.calls if c[:2] == ("pr", "create")]
    assert len(create) == 1 and "--draft" not in create[0] and "jr-review" in create[0] and tip in create[0][create[0].index("--body") + 1]
    remote = _g(repo, "ls-remote", "origin", f"refs/heads/{rw.branch_for(RKEY)}").split()[0]
    assert r["tip2"] == remote == _g(repo, "rev-parse", f"refs/heads/{rw.branch_for(RKEY)}") != tip
    assert _g(repo, "worktree", "list").count("\n") == 0                                    # throwaway worktree removed


def test_a_failing_check_at_tip_pushes_nothing(repo):
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))

    def bad(wt, today):
        raise relay.Defer("scripts/validate.py failed at TIP: 1 error")

    with pytest.raises(relay.Defer, match="validate"):
        relay.relay_branch(repo, RKEY, repo_slug=SLUG, today="2026-11-29", gh=FakeGh(), checks=bad)
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{rw.branch_for(RKEY)}") == ""


def test_candidates_are_local_research_branches_ahead_of_main(repo):
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    _g(repo, "branch", "jr/research-0000000000000000", "origin/main")                       # no commits ahead
    assert relay.candidates(repo) == [RKEY]


def test_a_branch_with_only_the_attempt_bookkeeping_is_never_relayed(repo):
    """Review BLOCK of #2213: the step-1 `attempt` commit alone is work never done."""
    _branch(repo, RKEY, {}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    with pytest.raises(relay.Defer, match="only docs/demand/ changed"):
        _relay(repo, RKEY, dry_run=True)


def test_a_validated_item_is_relayed_although_its_receipt_is_still_in_research(repo):
    """Review BLOCK 2 of #2213: `validate` changes only the queue candidate; the receipt's phase becomes 'author'
    only through `link`, which the relay itself runs at R7. Gating on the receipt deferred every item forever."""
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES))
    assert _relay(repo, RKEY, dry_run=True)["action"] == "would relay"


@pytest.mark.parametrize("candidate", [_candidate(RKEY, "new"), {**_candidate(RKEY), "validation": {"identity_verified": True}}])
def test_an_unvalidated_work_item_is_never_relayed(repo, candidate):
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES), candidate)
    with pytest.raises(relay.Defer, match="not validated at TIP"):
        _relay(repo, RKEY, dry_run=True)


def test_a_work_item_with_no_queue_candidate_at_tip_is_never_relayed(repo):
    _branch(repo, RKEY, {"jr/vendor_extractors/adafruit.py": "\n"}, _row(RKEY, rw.SOURCE_RESOLVER, **RES), _candidate(SKEY))
    with pytest.raises(relay.Defer, match="0 queue candidates"):
        _relay(repo, RKEY, dry_run=True)


def test_a_settle_needs_no_validation_and_only_bookkeeping(repo):
    _branch(repo, RKEY, {}, {**_row(RKEY, rw.SOURCE_RESOLVER, **RES), "state": "abandoned"}, _candidate(RKEY, "new"))
    assert _relay(repo, RKEY, dry_run=True)["title"] == f"chore(demand): settle {RKEY} abandoned"


def test_the_link_runs_mains_work_record_without_tokens(monkeypatch, tmp_path):
    """Review BLOCK 3 of #2213: the branch's own work_record.py never runs, and never with credentials."""
    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setenv("GH_TOKEN", "secret-gh"); monkeypatch.setenv("GITHUB_TOKEN", "secret-gha")
    monkeypatch.setattr(relay.subprocess, "run", fake_run)
    relay._link(tmp_path, "k", "https://github.com/o/r/pull/1", "2026-11-29")
    cmd, kw = calls[0]
    assert cmd[1] == str(relay.REPO / "jr" / "work_record.py")                  # main's copy, not the TIP's
    assert "--demand-dir" in cmd and cmd[cmd.index("--demand-dir") + 1] == str(tmp_path / "docs" / "demand")
    assert set(kw["env"]) == {"PATH", "HOME"} and kw["env"]["HOME"] != str(Path.home())


# delegate_alive (2026-12-07 [REAL] 13:17Z): `pgrep -f delegate_coder` matched an operator's ssh shell whose command
# text named the file, and would match the hourly review delegates and the tick's research delegates on other clones.
# Alive means: the delegate's own script, working in THIS clone (`--repo`).

def _clones(tmp_path):
    clone, other = tmp_path / "exec", tmp_path / "review"
    clone.mkdir(); other.mkdir()
    link = tmp_path / "exec-link"
    link.symlink_to(clone)
    return clone, other, link


def _daemon(repo):
    """The re-exec'd background delegate (delegate_coder.py's os.execv relaunch)."""
    return ["/usr/bin/python3", "/home/u/.dasbrowcoder/delegate_coder.py", "--repo", str(repo), "--branch",
            "jr/research-x", "--task", "t", "--background"]


def test_a_shell_that_only_names_the_delegate_is_not_a_delegate(tmp_path):
    clone, _, _ = _clones(tmp_path)
    shell = ["bash", "-c", f"pgrep -fc 'delegate_coder\\.py' && ls {clone}"]
    assert relay.delegate_alive(clone, procs=[shell]) is False


def test_a_delegate_working_in_another_clone_is_not_this_clones_delegate(tmp_path):
    clone, other, _ = _clones(tmp_path)
    assert relay.delegate_alive(clone, procs=[_daemon(other)]) is False


def test_the_lane_wrapper_that_names_the_fallback_delegate_is_not_the_delegate(tmp_path):
    clone, _, _ = _clones(tmp_path)
    wrapper = ["/venv/bin/python", "jr/model_lanes.py", "delegate", "--fallback-python", "/usr/bin/python3",
               "--fallback-delegate", "/home/u/.dasbrowcoder/delegate_coder.py", "--", "--repo", str(clone),
               "--branch", "jr/research-x", "--background"]
    assert relay.delegate_alive(clone, procs=[wrapper]) is False


def test_the_delegate_working_in_this_clone_is_alive_also_through_a_symlink(tmp_path):
    clone, other, link = _clones(tmp_path)
    assert relay.delegate_alive(clone, procs=[_daemon(other), _daemon(clone)]) is True
    assert relay.delegate_alive(clone, procs=[_daemon(link)]) is True
    assert relay.delegate_alive(link, procs=[["python3", "-u", "/x/delegate_coder.py", f"--repo={clone}"]]) is True
    assert relay.delegate_alive(clone, procs=[]) is False


def test_relay_main_defers_through_the_helper_with_its_reason_unchanged(tmp_path, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(relay, "delegate_alive", lambda clone, procs=None: seen.append(Path(clone)) or True)
    assert relay.main(["--clone", str(tmp_path)]) == 0
    assert seen == [tmp_path]
    assert json.loads(capsys.readouterr().out) == {"action": "defer", "reason": "the coding delegate is still running"}


# R8 — refresh onto main (2026-12-07 [REAL]: #2581's queue append collided with #2578's at the dict tail; GitHub runs no
# pull_request workflow on a conflicted PR, so quotes/validate/demand-guard/canary never started).

def _main_moves(clone, other=SKEY):
    """main gains another item's receipt and candidate at both tails, after the branch forked."""
    _g(clone, "checkout", "-q", "--detach", "origin/main")
    rows = json.loads((clone / relay.RECEIPTS).read_text())["receipts"]
    _write(clone, relay.RECEIPTS, _receipts(rows + [_row(other, "gsc_query")]))
    q = json.loads((clone / relay.QUEUE).read_text())
    q["candidates"][other] = _candidate(other, status="new")
    _write(clone, relay.QUEUE, json.dumps(q, indent=1))
    _g(clone, "add", "-A"); _g(clone, "commit", "-qm", "main: another item")
    _g(clone, "push", "-q", "origin", "HEAD:main"); _g(clone, "fetch", "-q", "origin")
    _g(clone, "checkout", "-q", "--detach", "origin/main")


@pytest.fixture
def forked(repo, monkeypatch):
    """main holds QKEY's item and RKEY's reservation; the RKEY branch appends its candidate and stamps its receipt."""
    import work_record
    monkeypatch.setattr(work_record, "_guard", lambda queue, doc, today: None)
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE), _row(RKEY, rw.SOURCE_RESOLVER, **RES)]))
    _write(repo, relay.QUEUE, json.dumps({"version": 1, "candidates": {QKEY: _candidate(QKEY, status="new")}}, indent=1))
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main: two items"); _g(repo, "push", "-q", "origin", "HEAD:main")
    _g(repo, "fetch", "-q", "origin")
    b = rw.branch_for(RKEY)
    _g(repo, "checkout", "-q", "-b", b, "origin/main")
    _write(repo, "jr/vendor_extractors/adafruit.py", "x = 1\n")
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", f"work {RKEY}")
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE),
                                            _row(RKEY, rw.SOURCE_RESOLVER, last_attempt_on="2026-11-29", **RES)]))
    q = json.loads((repo / relay.QUEUE).read_text())
    q["candidates"][RKEY] = _candidate(RKEY)
    _write(repo, relay.QUEUE, json.dumps(q, indent=1))
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", f"chore(demand): validate {RKEY}")
    return repo


def _in_process_refresh(wt, key, today):
    """The relay's refresh step without the subprocess: main's work_record.refresh in the TIP worktree."""
    import work_record
    work_record.refresh(wt / "docs" / "demand", key, onto="origin/main", today=today)


def _linking(wt, key, url, today):
    doc = json.loads((wt / relay.RECEIPTS).read_text())
    for r in doc["receipts"]:
        if r["key"] == key:
            r["pr_url"] = url
    _write(wt, relay.RECEIPTS, json.dumps(doc, indent=1))


def _merges_clean(clone, ref):
    return subprocess.run(["git", "merge-tree", "--write-tree", "origin/main", ref], cwd=clone,
                          capture_output=True).returncode == 0


def test_a_branch_whose_pair_conflicts_with_main_is_refreshed_then_relayed(forked):
    b = rw.branch_for(RKEY)
    tip = _g(forked, "rev-parse", f"refs/heads/{b}")
    _main_moves(forked)
    assert not _merges_clean(forked, tip)
    assert _relay(forked, RKEY, dry_run=True, refresh=_in_process_refresh)["action"] == "would refresh"
    assert not _g(forked, "ls-remote", "origin", f"refs/heads/{b}")                       # a dry run pushes nothing
    gh = FakeGh()
    r = _relay(forked, RKEY, gh=gh, link=_linking, refresh=_in_process_refresh)
    assert r["action"] == "relayed" and r["refreshed_from"] == tip and r["tip"] != tip
    remote = _g(forked, "ls-remote", "origin", f"refs/heads/{b}").split()[0]
    assert remote == r["tip2"] and _merges_clean(forked, remote)
    assert _g(forked, "merge-base", "--is-ancestor", tip, remote) == ""                    # never a rewrite
    create = [c for c in gh.calls if c[:2] == ("pr", "create")][0]
    assert r["tip"] in create[create.index("--body") + 1]
    receipts = {x["key"]: x for x in json.loads(_g(forked, "show", f"{remote}:{relay.RECEIPTS}"))["receipts"]}
    assert set(receipts) == {QKEY, RKEY, SKEY} and receipts[RKEY]["last_attempt_on"] == "2026-11-29"
    cands = json.loads(_g(forked, "show", f"{remote}:{relay.QUEUE}"))["candidates"]
    assert set(cands) == {QKEY, RKEY, SKEY} and cands[RKEY] == _candidate(RKEY)


def test_an_existing_draft_resolver_pr_with_a_conflicted_pair_is_refreshed_pushed_and_readied(forked):
    b = rw.branch_for(RKEY)
    tip = _g(forked, "rev-parse", f"refs/heads/{b}")
    _g(forked, "push", "-q", "origin", f"{tip}:refs/heads/{b}")                           # the delegate pushed it
    _main_moves(forked)
    gh = FakeGh(existing=[{"number": 2581, "isDraft": True, "state": "OPEN"}])
    r = _relay(forked, RKEY, gh=gh, refresh=_in_process_refresh)
    assert r["action"] == "ready" and r["refreshed_from"] == tip
    remote = _g(forked, "ls-remote", "origin", f"refs/heads/{b}").split()[0]
    assert remote == r["tip"] == _g(forked, "rev-parse", f"refs/heads/{b}") != tip and _merges_clean(forked, remote)
    assert [c for c in gh.calls if c[:2] == ("pr", "ready")] == [("pr", "ready", "2581", "--repo", SLUG)]


BOARD = "data/boards/espressif/esp32-c6-devkitc-1/board.md"


@pytest.fixture
def opened_board(repo, monkeypatch):
    """main holds QKEY's item and SKEY's reservation; the SKEY branch adds its board, appends its candidate and stamps
    its receipt; the relay pushed it and opened its PR; then the day's first item merged: main moved under it."""
    import work_record
    monkeypatch.setattr(work_record, "_guard", lambda queue, doc, today: None)
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE), _row(SKEY, "gsc_query")]))
    _write(repo, relay.QUEUE, json.dumps({"version": 1, "candidates": {QKEY: _candidate(QKEY, status="new")}}, indent=1))
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main: two items"); _g(repo, "push", "-q", "origin", "HEAD:main")
    _g(repo, "fetch", "-q", "origin")
    b = rw.branch_for(SKEY)
    _g(repo, "checkout", "-q", "-b", b, "origin/main")
    _write(repo, BOARD, "---\nid: esp32-c6-devkitc-1\nname: ESP32-C6-DevKitC-1\n---\n")
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE),
                                            _row(SKEY, "gsc_query", last_attempt_on="2026-11-29",
                                                 pr_url="https://github.com/o/r/pull/9")]))
    q = json.loads((repo / relay.QUEUE).read_text())
    q["candidates"][SKEY] = _candidate(SKEY)
    _write(repo, relay.QUEUE, json.dumps(q, indent=1))
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", f"work {SKEY}")
    tip = _g(repo, "rev-parse", "HEAD")
    _g(repo, "push", "-q", "origin", f"{tip}:refs/heads/{b}")
    _main_moves(repo, other=RKEY)
    return repo, tip


@pytest.mark.parametrize("draft", [True, False])
def test_an_open_board_pr_whose_pair_conflicts_after_it_opened_is_refreshed_and_pushed(opened_board, draft):
    # 2026-12-15 [REAL]: the launcher relays each item right after its run. #2854 opened at 16:27Z, the day's first
    # item #2853 merged at 16:37:56Z, and #2854 (like #2819 and #2821 from Dec 14) then conflicted in
    # research-queue.json alone. The relay found the PR existing and deferred, and GitHub runs no workflow on a
    # conflicted PR, so nothing ever judged it again. A draft stays a draft: D6 is the demand canary's.
    repo, tip = opened_board
    b = rw.branch_for(SKEY)
    pr = {"number": 9, "isDraft": draft, "state": "OPEN"}
    assert not _merges_clean(repo, tip)
    dry = _relay(repo, SKEY, gh=FakeGh(existing=[pr]), dry_run=True, refresh=_in_process_refresh)
    assert dry["action"] == "would refresh" and dry["pr"] == 9
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0] == tip              # a dry run pushes nothing
    gh, checked = FakeGh(existing=[pr]), []
    r = relay.relay_branch(repo, SKEY, repo_slug=SLUG, today="2026-11-29", gh=gh, refresh=_in_process_refresh,
                           checks=lambda wt, today: checked.append(_g(wt, "rev-parse", "HEAD")))
    assert r["action"] == "refreshed" and r["pr"] == 9 and r["refreshed_from"] == tip and r["kind"] == "board"
    remote = _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0]
    assert remote == r["tip"] == _g(repo, "rev-parse", f"refs/heads/{b}") != tip and _merges_clean(repo, remote)
    assert checked == [remote]                                                               # R4 holds for TIP2
    assert _g(repo, "merge-base", "--is-ancestor", tip, remote) == ""                        # never a rewrite
    assert not [c for c in gh.calls if c[:2] in (("pr", "ready"), ("pr", "create"))]
    receipts = {x["key"]: x for x in json.loads(_g(repo, "show", f"{remote}:{relay.RECEIPTS}"))["receipts"]}
    assert set(receipts) == {QKEY, SKEY, RKEY} and receipts[SKEY]["last_attempt_on"] == "2026-11-29"
    cands = json.loads(_g(repo, "show", f"{remote}:{relay.QUEUE}"))["candidates"]
    assert set(cands) == {QKEY, SKEY, RKEY} and cands[SKEY] == _candidate(SKEY)
    assert _g(repo, "show", f"{remote}:{BOARD}") == _g(repo, "show", f"{tip}:{BOARD}")


@pytest.mark.parametrize("moved", ["remote", "local"])
def test_an_open_pr_whose_remote_branch_is_not_the_local_tip_is_never_refreshed(opened_board, moved):
    # only what the relay itself pushed is refreshed: never a commit someone else put on the PR, never a local
    # commit nobody relayed
    repo, tip = opened_board
    b = rw.branch_for(SKEY)
    _g(repo, "checkout", "-q", "--detach", tip)
    _write(repo, "other.txt", "x\n"); _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "a commit the relay never saw")
    extra = _g(repo, "rev-parse", "HEAD")
    _g(repo, "push", "-q", "origin", f"{extra}:refs/heads/{b}") if moved == "remote" else _g(repo, "branch", "-f", b, extra)
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    before = _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0]
    gh = FakeGh(existing=[{"number": 9, "isDraft": True, "state": "OPEN"}])
    with pytest.raises(relay.Defer, match="the remote branch is not the local tip of PR #9"):
        _relay(repo, SKEY, gh=gh, refresh=_in_process_refresh)
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0] == before


@pytest.mark.parametrize("state", ["CLOSED", "MERGED"])
def test_a_closed_or_merged_board_pr_with_a_conflicted_pair_is_never_touched(opened_board, state):
    # a person's close is a veto (jr/pending_prs.py): the relay never brings its branch back
    repo, tip = opened_board
    gh = FakeGh(existing=[{"number": 9, "isDraft": True, "state": state}])
    with pytest.raises(relay.Defer, match="already exists"):
        _relay(repo, SKEY, gh=gh, refresh=_in_process_refresh)
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{rw.branch_for(SKEY)}").split()[0] == tip


def test_relay_main_counts_a_refresh_in_its_summary(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(relay, "delegate_alive", lambda clone, procs=None: False)
    monkeypatch.setattr(relay, "_git", lambda *a, **k: "")
    monkeypatch.setattr(relay, "candidates", lambda clone: ["k1"])
    monkeypatch.setattr(relay, "relay_branch", lambda clone, key, **kw: {"key": key, "action": "refreshed", "pr": 9})
    assert relay.main(["--clone", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["summary"]["refreshed"] == 1


def test_a_conflict_outside_the_pair_defers_and_pushes_nothing(forked):
    b = rw.branch_for(RKEY)
    _g(forked, "checkout", "-q", "--detach", "origin/main")
    _write(forked, "jr/vendor_extractors/adafruit.py", "main = 2\n")
    _g(forked, "add", "-A"); _g(forked, "commit", "-qm", "main edits the same file")
    _g(forked, "push", "-q", "origin", "HEAD:main"); _g(forked, "fetch", "-q", "origin")
    with pytest.raises(relay.Defer, match="conflict outside the bookkeeping pair: jr/vendor_extractors/adafruit.py"):
        _relay(forked, RKEY, refresh=_in_process_refresh)
    assert not _g(forked, "ls-remote", "origin", f"refs/heads/{b}")


def test_a_branch_that_merges_clean_is_relayed_at_its_own_tip_as_before(forked):
    b = rw.branch_for(RKEY)
    tip = _g(forked, "rev-parse", f"refs/heads/{b}")
    calls = []
    r = _relay(forked, RKEY, gh=FakeGh(), link=_linking, refresh=lambda *a: calls.append(a))
    assert r["tip"] == tip and "refreshed_from" not in r and calls == []


# R8's refresh merge needs a git identity (2026-12-07 [REAL] 14:11Z: "Committer identity unknown" on the runner,
# whose identity lives only in the operator's global gitconfig, which the sandboxed refresh's throwaway HOME hides).

IDENT = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")


def _identity_only_in_a_global_gitconfig(monkeypatch, tmp_path, name="Runner Op", email="op@runner.test"):
    for k in IDENT:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    cfg = tmp_path / "global.gitconfig"
    cfg.write_text(f"[user]\n\tname = {name}\n\temail = {email}\n" if name else "[user]\n\tuseConfigOnly = true\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg))


def test_the_refresh_subprocess_gets_the_clones_effective_git_identity(repo, monkeypatch, tmp_path):
    _g(repo, "config", "--unset", "user.name"); _g(repo, "config", "--unset", "user.email")   # none in the clone
    _identity_only_in_a_global_gitconfig(monkeypatch, tmp_path)
    seen, real = [], subprocess.run

    def fake_run(argv, *a, **kw):
        if argv[0] == "git":
            return real(argv, *a, **kw)
        seen.append(kw.get("env") or {})
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(relay.subprocess, "run", fake_run)
    relay._refresh(repo, RKEY, "2026-12-07")
    env = seen[0]
    assert [env.get(k) for k in IDENT] == ["Runner Op", "op@runner.test", "Runner Op", "op@runner.test"]
    assert set(env) == {"PATH", "HOME", *IDENT}                                              # still no token


def test_a_refresh_with_no_git_identity_anywhere_defers_and_pushes_nothing(forked, monkeypatch, tmp_path):
    b = rw.branch_for(RKEY)
    _main_moves(forked)                                                  # the pair conflicts: R8 must refresh
    _g(forked, "config", "--unset", "user.name"); _g(forked, "config", "--unset", "user.email")
    _identity_only_in_a_global_gitconfig(monkeypatch, tmp_path, name=None)
    with pytest.raises(relay.Defer, match="no git identity"):
        _relay(forked, RKEY)                                                                 # the default refresh
    assert not _g(forked, "ls-remote", "origin", f"refs/heads/{b}")


def test_the_launcher_and_the_relay_share_one_identity_helper():
    import launcher
    assert launcher._identity is relay._identity and launcher.IDENTITY is relay.IDENTITY


# The local branch follows a push (R5/R7/R8). 2026-12-07 [REAL] 14:36Z: the exec clone had the branch CHECKED OUT (the
# delegate leaves HEAD there and the launcher leaves a live delegate's tree alone); `update-ref` moved HEAD under a
# worktree still at the old tip, leaving 15 staged differences and a launcher that would ABORT on a dirty clone.

def test_a_checked_out_branch_moves_with_its_tree_when_a_draft_is_refreshed_and_readied(forked):
    b = rw.branch_for(RKEY)
    tip = _g(forked, "rev-parse", f"refs/heads/{b}")
    _g(forked, "push", "-q", "origin", f"{tip}:refs/heads/{b}")
    _main_moves(forked)
    _g(forked, "checkout", "-q", b)                                              # as the delegate left it
    gh = FakeGh(existing=[{"number": 2581, "isDraft": True, "state": "OPEN"}])
    r = _relay(forked, RKEY, gh=gh, refresh=_in_process_refresh)
    assert r["action"] == "ready" and r["tip"] != tip
    assert _g(forked, "symbolic-ref", "--short", "HEAD") == b and _g(forked, "rev-parse", "HEAD") == r["tip"]
    assert _g(forked, "status", "--porcelain") == ""


def test_a_checked_out_branch_moves_with_its_tree_through_refresh_and_link(forked):
    b = rw.branch_for(RKEY)
    _main_moves(forked)
    _g(forked, "checkout", "-q", b)
    r = _relay(forked, RKEY, link=_linking, refresh=_in_process_refresh)
    assert _g(forked, "symbolic-ref", "--short", "HEAD") == b and _g(forked, "rev-parse", "HEAD") == r["tip2"]
    assert _g(forked, "status", "--porcelain") == ""


def test_a_checked_out_branch_with_a_dirty_tree_defers_before_any_push(forked):
    b = rw.branch_for(RKEY)
    _main_moves(forked)
    _g(forked, "checkout", "-q", b)
    _write(forked, "jr/leftover.py", "# a delegate's uncommitted work\n")
    with pytest.raises(relay.Defer, match=f"the clone has {b} checked out with a dirty tree"):
        _relay(forked, RKEY, link=_linking, refresh=_in_process_refresh)
    assert not _g(forked, "ls-remote", "origin", f"refs/heads/{b}")
    assert (forked / "jr" / "leftover.py").exists()


def test_a_detached_clone_moves_only_the_branch_ref_as_before(forked):
    b = rw.branch_for(RKEY)
    _main_moves(forked)                                                          # leaves the clone detached at main
    head = _g(forked, "rev-parse", "HEAD")
    r = _relay(forked, RKEY, link=_linking, refresh=_in_process_refresh)
    assert _g(forked, "rev-parse", f"refs/heads/{b}") == r["tip2"]
    assert _g(forked, "rev-parse", "HEAD") == head and _g(forked, "status", "--porcelain") == ""


# R8 and GitHub's update-branch (2026-12-19 [REAL]: #2920). Jr's chores retry (jr/chores.py) merged main into the open
# PR on GitHub's side; the day's demand snapshot then conflicted it in the pair; R8 deferred because the remote was no
# longer the local tip, and the chores retry cannot update a conflicted branch, so no workflow ever ran again.

@pytest.fixture
def brought_up_to_date(repo, monkeypatch):
    """opened_board, except that before main touched the pair again, GitHub merged main into the PR (update-branch):
    the remote branch is TIP plus one clean merge commit of main; the local branch is still TIP."""
    import work_record
    monkeypatch.setattr(work_record, "_guard", lambda queue, doc, today: None)
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE), _row(SKEY, "gsc_query")]))
    _write(repo, relay.QUEUE, json.dumps({"version": 1, "candidates": {QKEY: _candidate(QKEY, status="new")}}, indent=1))
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main: two items"); _g(repo, "push", "-q", "origin", "HEAD:main")
    _g(repo, "fetch", "-q", "origin")
    b = rw.branch_for(SKEY)
    _g(repo, "checkout", "-q", "-b", b, "origin/main")
    _write(repo, BOARD, "---\nid: esp32-c6-devkitc-1\nname: ESP32-C6-DevKitC-1\n---\n")
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE),
                                            _row(SKEY, "gsc_query", last_attempt_on="2026-11-29",
                                                 pr_url="https://github.com/o/r/pull/9")]))
    q = json.loads((repo / relay.QUEUE).read_text())
    q["candidates"][SKEY] = _candidate(SKEY)
    _write(repo, relay.QUEUE, json.dumps(q, indent=1))
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", f"work {SKEY}")
    tip = _g(repo, "rev-parse", "HEAD")
    _g(repo, "push", "-q", "origin", f"{tip}:refs/heads/{b}")
    _g(repo, "checkout", "-q", "--detach", "origin/main")                 # main moves outside the pair
    _write(repo, "docs/elsewhere.md", "a tick wrote this\n"); _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main: a tick")
    _g(repo, "push", "-q", "origin", "HEAD:main"); _g(repo, "fetch", "-q", "origin")
    merged = _github_merge(repo, tip, "origin/main", b)
    _g(repo, "push", "-q", "origin", f"{merged}:refs/heads/{b}")
    _main_moves(repo, other=RKEY)                                         # then the pair conflicts
    return repo, tip, merged


def _github_merge(repo, tip, main_ref, b, extra=None):
    """The commit GitHub's update-branch writes: first parent TIP, second parent main; `extra` adds a file to it."""
    _g(repo, "checkout", "-q", "--detach", tip)
    _g(repo, "merge", "-q", "--no-ff", "--no-commit", main_ref)
    if extra:
        _write(repo, extra, "not main's\n"); _g(repo, "add", "-A")
    _g(repo, "commit", "-qm", f"Merge branch 'main' into {b}")
    merged = _g(repo, "rev-parse", "HEAD")
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    return merged


def test_an_open_pr_that_github_brought_up_to_date_is_refreshed_from_that_merge(brought_up_to_date):
    repo, tip, merged = brought_up_to_date
    b = rw.branch_for(SKEY)
    pr = {"number": 9, "isDraft": True, "state": "OPEN"}
    assert not _merges_clean(repo, merged)
    dry = _relay(repo, SKEY, gh=FakeGh(existing=[pr]), dry_run=True, refresh=_in_process_refresh)
    assert dry["action"] == "would refresh" and dry["pr"] == 9
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0] == merged           # a dry run pushes nothing
    assert _g(repo, "rev-parse", f"refs/heads/{b}") == tip                                    # nor moves the branch
    checked = []
    r = relay.relay_branch(repo, SKEY, repo_slug=SLUG, today="2026-11-29", gh=FakeGh(existing=[pr]),
                           refresh=_in_process_refresh, checks=lambda wt, today: checked.append(_g(wt, "rev-parse", "HEAD")))
    assert r["action"] == "refreshed" and r["refreshed_from"] == merged
    remote = _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0]
    assert remote == r["tip"] == _g(repo, "rev-parse", f"refs/heads/{b}") and _merges_clean(repo, remote)
    assert checked == [remote]
    assert _g(repo, "merge-base", "--is-ancestor", merged, remote) == ""                     # never a rewrite
    assert _g(repo, "show", f"{remote}:docs/elsewhere.md") == "a tick wrote this"
    assert set(json.loads(_g(repo, "show", f"{remote}:{relay.QUEUE}"))["candidates"]) == {QKEY, SKEY, RKEY}


@pytest.mark.parametrize("how", ["a merge that adds a file", "a merge of a branch that is not main"])
def test_a_remote_merge_that_is_not_exactly_main_merged_in_is_never_adopted(brought_up_to_date, how):
    repo, tip, merged = brought_up_to_date
    b = rw.branch_for(SKEY)
    if how == "a merge that adds a file":
        foreign = _github_merge(repo, tip, f"{merged}^2", b, extra="docs/smuggled.md")
    else:
        _g(repo, "checkout", "-q", "--detach", f"{merged}^2")
        _write(repo, "docs/side.md", "off main\n"); _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "a side branch")
        side = _g(repo, "rev-parse", "HEAD")
        _g(repo, "checkout", "-q", "--detach", "origin/main")
        foreign = _github_merge(repo, tip, side, b)
    _g(repo, "push", "-q", "-f", "origin", f"{foreign}:refs/heads/{b}")
    gh = FakeGh(existing=[{"number": 9, "isDraft": True, "state": "OPEN"}])
    with pytest.raises(relay.Defer, match="the remote branch is not the local tip of PR #9"):
        _relay(repo, SKEY, gh=gh, refresh=_in_process_refresh)
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0] == foreign
    assert _g(repo, "rev-parse", f"refs/heads/{b}") == tip


def test_the_conflict_r8_judges_is_the_pr_head_s_once_github_s_merge_is_adopted(repo, monkeypatch):
    """Review BLOCK of #2978: the branch and main both change a file A -> B, GitHub's update-branch merges clean, then
    main changes it B -> C and touches the pair. The PR head (the merge) conflicts only in the pair; the local tip,
    whose merge base still holds A, would also conflict in that file. R8 must judge the PR head."""
    import work_record
    monkeypatch.setattr(work_record, "_guard", lambda queue, doc, today: None)
    shared = "data/boards/espressif/esp32-c6-devkitc-1/notes.md"
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE), _row(SKEY, "gsc_query")]))
    _write(repo, relay.QUEUE, json.dumps({"version": 1, "candidates": {QKEY: _candidate(QKEY, status="new")}}, indent=1))
    _write(repo, shared, "A\n")
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main: two items"); _g(repo, "push", "-q", "origin", "HEAD:main")
    _g(repo, "fetch", "-q", "origin")
    b = rw.branch_for(SKEY)
    _g(repo, "checkout", "-q", "-b", b, "origin/main")
    _write(repo, BOARD, "---\nid: esp32-c6-devkitc-1\nname: ESP32-C6-DevKitC-1\n---\n")
    _write(repo, shared, "B\n")
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE),
                                            _row(SKEY, "gsc_query", last_attempt_on="2026-11-29",
                                                 pr_url="https://github.com/o/r/pull/9")]))
    q = json.loads((repo / relay.QUEUE).read_text())
    q["candidates"][SKEY] = _candidate(SKEY)
    _write(repo, relay.QUEUE, json.dumps(q, indent=1))
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", f"work {SKEY}")
    tip = _g(repo, "rev-parse", "HEAD")
    _g(repo, "push", "-q", "origin", f"{tip}:refs/heads/{b}")
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    _write(repo, shared, "B\n"); _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main: the same change")
    _g(repo, "push", "-q", "origin", "HEAD:main"); _g(repo, "fetch", "-q", "origin")
    merged = _github_merge(repo, tip, "origin/main", b)
    _g(repo, "push", "-q", "origin", f"{merged}:refs/heads/{b}")
    _write(repo, shared, "C\n"); _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main: B -> C")
    _g(repo, "push", "-q", "origin", "HEAD:main"); _g(repo, "fetch", "-q", "origin")
    _main_moves(repo, other=RKEY)
    with pytest.raises(relay.Defer, match="conflict outside the bookkeeping pair"):
        relay._pair_conflict(repo, tip)                                     # the local tip would say a board conflict
    assert relay._pair_conflict(repo, merged) is True                       # the PR head conflicts in the pair alone
    r = _relay(repo, SKEY, gh=FakeGh(existing=[{"number": 9, "isDraft": True, "state": "OPEN"}]),
               refresh=_in_process_refresh)
    assert r["action"] == "refreshed" and r["refreshed_from"] == merged
    remote = _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0]
    assert _merges_clean(repo, remote) and _g(repo, "show", f"{remote}:{shared}") == "C"


def test_a_side_branch_main_merged_later_is_not_a_main_tip_and_is_never_adopted(brought_up_to_date):
    # review BLOCK of #2978 (second head): side commit S is merged into the PR, then main merges S as its second parent.
    # S is reachable from main but was never main's tip, so update-branch could not have written that merge.
    repo, tip, merged = brought_up_to_date
    b = rw.branch_for(SKEY)
    _g(repo, "checkout", "-q", "--detach", f"{merged}^2")                  # the main GitHub merged, plus one commit
    _write(repo, "docs/side.md", "a side commit\n"); _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "side")
    side = _g(repo, "rev-parse", "HEAD")
    foreign = _github_merge(repo, tip, side, b)
    _g(repo, "push", "-q", "-f", "origin", f"{foreign}:refs/heads/{b}")
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    _g(repo, "merge", "-q", "--no-ff", "-m", "main merges the side commit", side)
    _g(repo, "push", "-q", "origin", "HEAD:main"); _g(repo, "fetch", "-q", "origin")
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    assert _g(repo, "merge-base", "--is-ancestor", side, "origin/main") == ""
    assert not _merges_clean(repo, foreign)
    with pytest.raises(relay.Defer, match="the remote branch is not the local tip of PR #9"):
        _relay(repo, SKEY, gh=FakeGh(existing=[{"number": 9, "isDraft": True, "state": "OPEN"}]),
               refresh=_in_process_refresh)
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0] == foreign


def _open_with_a_clean_tip(repo, monkeypatch):
    """An open board PR whose local tip merges clean onto main; main holds docs/shared.md for later edits."""
    import work_record
    monkeypatch.setattr(work_record, "_guard", lambda queue, doc, today: None)
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE), _row(SKEY, "gsc_query")]))
    _write(repo, relay.QUEUE, json.dumps({"version": 1, "candidates": {QKEY: _candidate(QKEY, status="new")}}, indent=1))
    _write(repo, "docs/shared.md", "A\n")
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main: two items"); _g(repo, "push", "-q", "origin", "HEAD:main")
    _g(repo, "fetch", "-q", "origin")
    b = rw.branch_for(SKEY)
    _g(repo, "checkout", "-q", "-b", b, "origin/main")
    _write(repo, BOARD, "---\nid: esp32-c6-devkitc-1\nname: ESP32-C6-DevKitC-1\n---\n")
    _write(repo, relay.RECEIPTS, _receipts([_row(QKEY, rw.SOURCE_QUOTE),
                                            _row(SKEY, "gsc_query", last_attempt_on="2026-11-29",
                                                 pr_url="https://github.com/o/r/pull/9")]))
    q = json.loads((repo / relay.QUEUE).read_text())
    q["candidates"][SKEY] = _candidate(SKEY)
    _write(repo, relay.QUEUE, json.dumps(q, indent=1))
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", f"work {SKEY}")
    return _g(repo, "rev-parse", "HEAD"), b


def _commit_on(repo, ref, msg, receipt_state=None, shared=None, other=None):
    """A commit on REF that sets QKEY's receipt state, docs/shared.md or another file; returns its id."""
    _g(repo, "checkout", "-q", "--detach", ref)
    if receipt_state:
        doc = json.loads((repo / relay.RECEIPTS).read_text())
        for r in doc["receipts"]:
            if r["key"] == QKEY:
                r["state"] = receipt_state
        _write(repo, relay.RECEIPTS, json.dumps(doc, indent=1))
    if shared:
        _write(repo, "docs/shared.md", shared)
    if other:
        _write(repo, "docs/other.md", other)
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", msg)
    return _g(repo, "rev-parse", "HEAD")


def _main_to(repo, commit):
    _g(repo, "push", "-q", "origin", f"{commit}:main"); _g(repo, "fetch", "-q", "origin")
    _g(repo, "checkout", "-q", "--detach", "origin/main")


OPEN9 = {"number": 9, "isDraft": True, "state": "OPEN"}


@pytest.mark.parametrize("where", ["the pair", "a file outside the pair"])
def test_an_unverified_remote_that_may_conflict_defers_with_its_reason_when_the_local_tip_merges_clean(
        repo, monkeypatch, where):
    # review BLOCKs of #2978 (second and third heads): a commit someone else put on the PR conflicts, in the pair or
    # outside it; the local tip does not. The PR is conflicted all the same, so the relay says why it will not refresh.
    tip, b = _open_with_a_clean_tip(repo, monkeypatch)
    if where == "the pair":
        foreign = _commit_on(repo, tip, "a commit the relay never saw", receipt_state="abandoned")
        main = _commit_on(repo, "origin/main", "main settles QKEY", receipt_state="settled")
    else:
        foreign = _commit_on(repo, tip, "a commit the relay never saw", shared="B\n")
        main = _commit_on(repo, "origin/main", "main edits the shared file", shared="C\n")
    _g(repo, "push", "-q", "origin", f"{foreign}:refs/heads/{b}")
    _main_to(repo, main)
    assert _merges_clean(repo, tip) and not _merges_clean(repo, foreign)
    with pytest.raises(relay.Defer, match=r"the remote branch is not the local tip of PR #9 \(\w+ is not a merge of main\)"):
        _relay(repo, SKEY, gh=FakeGh(existing=[OPEN9]), refresh=_in_process_refresh)
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0] == foreign


def test_r8_judges_the_remote_it_fetched_not_a_stale_listing(repo, monkeypatch):
    # review BLOCK of #2978 (third head): ls-remote lists A (clean), then the branch moves to B (conflicted) before the
    # fetch. The head judged is the one fetched, B.
    tip, b = _open_with_a_clean_tip(repo, monkeypatch)
    stale = _commit_on(repo, tip, "a clean commit someone pushed", other="x\n")
    moved = _commit_on(repo, stale, "then one that conflicts", receipt_state="abandoned")
    _g(repo, "push", "-q", "origin", f"{moved}:refs/heads/{b}")
    _main_to(repo, _commit_on(repo, "origin/main", "main settles QKEY", receipt_state="settled"))
    assert _merges_clean(repo, tip) and _merges_clean(repo, stale) and not _merges_clean(repo, moved)
    real, listed = relay._git, []

    def git(clone, *args, check=True):
        if args[:1] == ("ls-remote",) and not listed:
            listed.append(args)
            return f"{stale}\trefs/heads/{b}"
        return real(clone, *args, check=check)
    monkeypatch.setattr(relay, "_git", git)
    with pytest.raises(relay.Defer, match="the remote branch is not the local tip of PR #9"):
        _relay(repo, SKEY, gh=FakeGh(existing=[OPEN9]), refresh=_in_process_refresh)
    assert listed and real(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0] == moved


def test_r8_reads_the_pr_head_from_its_own_ref_not_the_shared_fetch_head(brought_up_to_date, monkeypatch):
    # review BLOCK of #2978 (fourth head): another fetch in the same clone (here `git fetch origin main`) finishes
    # between the relay's fetch of the PR head and its read; FETCH_HEAD then names main, not the PR head.
    repo, tip, merged = brought_up_to_date
    real = relay._git

    def git(clone, *args, check=True):
        out = real(clone, *args, check=check)
        if args[:1] == ("fetch",) and any(rw.branch_for(SKEY) in a for a in args):
            real(clone, "fetch", "-q", "origin", "main")
        return out
    monkeypatch.setattr(relay, "_git", git)
    r = _relay(repo, SKEY, gh=FakeGh(existing=[OPEN9]), refresh=_in_process_refresh)
    assert r["action"] == "refreshed" and r["refreshed_from"] == merged
    assert not real(repo, "for-each-ref", "refs/relay")                   # the relay's own ref does not linger


def test_two_relays_reading_the_same_pr_head_keep_their_snapshots_apart(brought_up_to_date, monkeypatch):
    # review BLOCK of #2978 (fifth head): a dry run of the same PR, in the same clone, lands between the live run's fetch
    # and its read, and reads and deletes its own snapshot; the live run's snapshot must survive it.
    repo, tip, merged = brought_up_to_date
    real, nested, started = relay._git, [], []

    def git(clone, *args, check=True):
        out = real(clone, *args, check=check)
        if args[:1] == ("fetch",) and any(rw.branch_for(SKEY) in a for a in args) and not started:
            started.append(True)                                             # one nested run, never a second
            nested.append(relay.relay_branch(repo, SKEY, repo_slug=SLUG, today="2026-11-29", dry_run=True,
                                             gh=FakeGh(existing=[OPEN9]), checks=lambda wt, today: None,
                                             refresh=_in_process_refresh))
        return out
    monkeypatch.setattr(relay, "_git", git)
    r = _relay(repo, SKEY, gh=FakeGh(existing=[OPEN9]), refresh=_in_process_refresh)
    assert nested and nested[0]["action"] == "would refresh"
    assert r["action"] == "refreshed" and r["refreshed_from"] == merged
    assert not real(repo, "for-each-ref", "refs/relay")


def test_reading_the_pr_head_leaves_fetch_head_as_the_last_other_fetch_wrote_it(brought_up_to_date):
    # review BLOCK of #2978 (fifth head): another process in the clone may be about to read its own FETCH_HEAD
    repo, tip, merged = brought_up_to_date
    _g(repo, "fetch", "-q", "origin", "main")
    before = (repo / ".git" / "FETCH_HEAD").read_text()
    assert _relay(repo, SKEY, gh=FakeGh(existing=[OPEN9]), dry_run=True, refresh=_in_process_refresh)["action"] == \
        "would refresh"
    assert (repo / ".git" / "FETCH_HEAD").read_text() == before


def test_a_clean_merge_of_a_main_commit_that_was_never_its_tip_is_adopted(repo, monkeypatch):
    # review BLOCK of #2978 (sixth head): main moves A -> S1 -> S2 in one push, so S1 was never its tip, and the PR holds
    # a clean merge of S1. Git cannot tell that from a merge GitHub wrote, and need not: every byte is the tip's or
    # main's. R8 refreshes it, on purpose.
    tip, b = _open_with_a_clean_tip(repo, monkeypatch)
    s1 = _commit_on(repo, "origin/main", "main: an unrelated file", other="x\n")
    merged = _github_merge(repo, tip, s1, b)
    _g(repo, "push", "-q", "origin", f"{merged}:refs/heads/{b}")
    _g(repo, "update-ref", "refs/remotes/origin/main", s1)                  # S2 is committed on S1 and pushed with it
    _main_moves(repo, other=RKEY)
    assert _g(repo, "rev-parse", "origin/main^") == s1 and not _merges_clean(repo, merged)
    r = _relay(repo, SKEY, gh=FakeGh(existing=[OPEN9]), refresh=_in_process_refresh)
    assert r["action"] == "refreshed" and r["refreshed_from"] == merged
    remote = _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0]
    assert _merges_clean(repo, remote)
    assert set(_g(repo, "diff", "--name-only", f"origin/main...{remote}").split()) <= {BOARD, relay.QUEUE, relay.RECEIPTS}


def _tree_with(repo, base, path: bytes, text: bytes) -> str:
    """BASE's tree with PATH set to TEXT, written without a working tree (macOS refuses a name that is not UTF-8)."""
    import os
    env = {**os.environ, "GIT_INDEX_FILE": str(repo / ".git" / "relay-test-index")}
    subprocess.run(["git", "read-tree", base], cwd=repo, env=env, check=True)
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo, input=text, capture_output=True,
                          check=True).stdout.strip()
    subprocess.run([b"git", b"update-index", b"--add", b"--cacheinfo", b"100644," + blob + b"," + path], cwd=repo,
                   env=env, check=True)
    tree = subprocess.run(["git", "write-tree"], cwd=repo, env=env, capture_output=True, check=True).stdout.strip()
    os.remove(env["GIT_INDEX_FILE"])
    return tree.decode()


def _commit_tree(repo, tree, *parents):
    return _g(repo, "commit-tree", tree, *[a for p in parents for a in ("-p", p)], "-m", "plumbing")


def test_a_hand_resolved_merge_on_a_path_that_is_not_utf8_defers_and_never_crashes(repo, monkeypatch):
    # review BLOCK of #2978 (seventh head): TIP and a main commit both add a path whose name holds byte 0xff, and the PR
    # head resolves that conflict by hand. Replaying the merge prints the raw path; decoding it as text raised
    # UnicodeDecodeError, and a crash stops the whole relay run, not this key only.
    tip0, b = _open_with_a_clean_tip(repo, monkeypatch)
    _g(repo, "checkout", "-q", "--detach", "origin/main")
    path = b"docs/\xff.md"
    tip = _commit_tree(repo, _tree_with(repo, tip0, path, b"tip\n"), tip0)
    _g(repo, "update-ref", f"refs/heads/{b}", tip)
    main = _commit_tree(repo, _tree_with(repo, "origin/main", path, b"main\n"), _g(repo, "rev-parse", "origin/main"))
    _g(repo, "push", "-q", "origin", f"{main}:main"); _g(repo, "fetch", "-q", "origin")     # never checked out
    resolved = _commit_tree(repo, _tree_with(repo, tip, path, b"resolved by hand\n"), tip, main)
    _g(repo, "push", "-q", "origin", f"{resolved}:refs/heads/{b}")
    with pytest.raises(relay.Defer, match="the remote branch is not the local tip of PR #9"):
        _relay(repo, SKEY, gh=FakeGh(existing=[OPEN9]), refresh=_in_process_refresh)
    assert _g(repo, "ls-remote", "origin", f"refs/heads/{b}").split()[0] == resolved
