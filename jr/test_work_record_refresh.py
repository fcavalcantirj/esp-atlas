"""jr/work_record.py refresh — a work branch's own entries of the demand pair, transplanted onto main's copies when
main moved the same files (2026-12-07: #2581's queue append collided with #2578's at the dict tail; GitHub runs no
pull_request workflow on a conflicted PR, so it starved silently). Real git; the broker's whole-pair guard is the one
every command runs (tested in test_work_record.py) and is faked here, so these tests cover the transplant and its
refusals."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import work_record

Q, R = "docs/demand/research-queue.json", "docs/demand/work-receipts.json"
KEY, OTHER, NEXT = "resolver-" + "a" * 24, "resolver-" + "b" * 24, "resolver-" + "c" * 24


def _g(cwd, *a, check=True):
    return subprocess.run(["git", *a], cwd=cwd, check=check, capture_output=True, text=True)


def _put(root: Path, rel: str, doc: dict):
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")


def _rec(key, **extra):
    return {"key": key, "branch": f"jr/research-{key}", "state": "reserved", "phase": "research", **extra}


def _cand(key, **extra):
    return {"term": f"term {key[-4:]}", "status": "new", "_key": key, **extra}


def _pair(root, receipts, candidates, msg):
    _put(root, R, {"version": 1, "receipts": receipts})
    _put(root, Q, {"version": 1, "max_new_per_day": 5, "candidates": candidates})
    _g(root, "add", "-A"); _g(root, "commit", "-qm", msg)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """main: OTHER's receipt and candidate, and KEY's reservation. Branch: KEY's candidate appended and its receipt
    stamped. main then appends NEXT at both tails: the pair conflicts, nothing else does."""
    monkeypatch.setattr(work_record.rw, "candidate_key", lambda c: c.get("_key"))
    monkeypatch.setattr(work_record, "_guard", lambda queue, doc, today: None)
    root = tmp_path / "w"
    _g(tmp_path, "init", "-q", "-b", "main", str(root))
    _g(root, "config", "user.email", "t@t"); _g(root, "config", "user.name", "t")
    _pair(root, [_rec(OTHER), _rec(KEY)], {"term other": _cand(OTHER)}, "base")
    _g(root, "checkout", "-q", "-b", "work")
    (root / "jr").mkdir(); (root / "jr" / "x.py").write_text("work = 1\n")
    _pair(root, [_rec(OTHER), _rec(KEY, last_attempt_on="2026-12-07")],
          {"term other": _cand(OTHER), "term mine": _cand(KEY, status="validated")}, "work")
    _g(root, "checkout", "-q", "main")
    _pair(root, [_rec(OTHER), _rec(KEY), _rec(NEXT)], {"term other": _cand(OTHER), "term next": _cand(NEXT)}, "main moves")
    _g(root, "checkout", "-q", "work")
    return root


def _refresh(root, **kw):
    return work_record.refresh(root / "docs" / "demand", KEY, onto="main", today="2026-12-07", **kw)


def _doc(root, ref, rel):
    return json.loads(_g(root, "show", f"{ref}:{rel}").stdout)


def test_refresh_transplants_the_branchs_own_entries_onto_mains_pair_and_leaves_a_merge_to_commit(repo):
    assert _g(repo, "merge-tree", "--write-tree", "main", "HEAD", check=False).returncode == 1
    out = _refresh(repo)
    main = _g(repo, "rev-parse", "main").stdout.strip()
    assert out["message"] == f"chore(demand): refresh {KEY} onto main {main[:8]}"
    assert _g(repo, "rev-parse", "-q", "--verify", "MERGE_HEAD").stdout.strip() == main
    assert _g(repo, "diff", "--name-only", "--diff-filter=U").stdout == ""
    _g(repo, "commit", "-q", "--no-edit", "-m", out["message"])
    assert _g(repo, "merge-tree", "--write-tree", "main", "HEAD", check=False).returncode == 0
    receipts = _doc(repo, "HEAD", R)["receipts"]
    assert [r["key"] for r in receipts] == [OTHER, KEY, NEXT]
    assert receipts[1] == _rec(KEY, last_attempt_on="2026-12-07")                 # the branch's own receipt, as it was
    cands = _doc(repo, "HEAD", Q)["candidates"]
    assert list(cands) == ["term other", "term next", "term mine"]
    assert cands["term mine"] == _cand(KEY, status="validated")
    assert _doc(repo, "HEAD", Q)["max_new_per_day"] == 5
    assert (repo / "jr" / "x.py").read_text() == "work = 1\n"                     # the branch's work is untouched


def test_refresh_dry_run_writes_nothing_and_starts_no_merge(repo):
    head = _g(repo, "rev-parse", "HEAD").stdout
    _refresh(repo, dry_run=True)
    assert _g(repo, "status", "--porcelain").stdout == "" and _g(repo, "rev-parse", "HEAD").stdout == head
    assert _g(repo, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode != 0


def _refused(repo, match):
    head = _g(repo, "rev-parse", "HEAD").stdout
    with pytest.raises(work_record.RecordError, match=match):
        _refresh(repo)
    assert _g(repo, "status", "--porcelain").stdout == "" and _g(repo, "rev-parse", "HEAD").stdout == head
    assert _g(repo, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode != 0


def test_refresh_refuses_a_branch_that_touches_another_entry_of_the_pair(repo):
    _pair(repo, [_rec(OTHER, state="abandoned"), _rec(KEY, last_attempt_on="2026-12-07")],
          {"term other": _cand(OTHER), "term mine": _cand(KEY, status="validated")}, "touches OTHER")
    _refused(repo, "another")


def test_refresh_refuses_when_main_changed_this_works_own_entry(repo):
    _g(repo, "checkout", "-q", "main")
    _pair(repo, [_rec(OTHER), _rec(KEY, state="abandoned"), _rec(NEXT)],
          {"term other": _cand(OTHER), "term next": _cand(NEXT)}, "main settles KEY")
    _g(repo, "checkout", "-q", "work")
    _refused(repo, "own")


def test_refresh_refuses_a_conflict_outside_the_pair(repo):
    _g(repo, "checkout", "-q", "main")
    (repo / "jr").mkdir(exist_ok=True); (repo / "jr" / "x.py").write_text("main = 2\n")
    _g(repo, "add", "-A"); _g(repo, "commit", "-qm", "main edits jr/x.py")
    _g(repo, "checkout", "-q", "work")
    _refused(repo, "outside the bookkeeping pair: jr/x.py")


def test_refresh_refuses_when_there_is_nothing_to_refresh(repo):
    _g(repo, "merge", "-q", "-s", "ours", "-m", "already merged", "main")
    _refused(repo, "nothing to refresh")


def test_refresh_refuses_a_pair_the_broker_would_refuse(repo, monkeypatch):
    def guard(queue, doc, today):
        raise work_record.RecordError("unreadable work receipt(s)")
    monkeypatch.setattr(work_record, "_guard", guard)
    _refused(repo, "unreadable")


def test_the_cli_names_refresh(repo, capsys):
    rc = work_record.main(["--demand-dir", str(repo / "docs" / "demand"), "--date", "2026-12-07", "refresh", KEY,
                           "--onto", "main"])
    assert rc == 0 and "refresh" in capsys.readouterr().out
    assert _g(repo, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode == 0
