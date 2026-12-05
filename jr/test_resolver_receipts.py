"""Resolver receipts settle by themselves (SPEC-demand-work-consumer.md, "Resolver work settles").

Main's pair on 2026-12-05 (fixtures copied byte for byte): four `resolver-*` receipts, all `reserved`.
- dimensions_mm (#2204) and download_mode (#2253) are merged and linked; their resolver_live proof was PENDING
  (0 of 13 and 0 of 20 boards gained), and the resolver pass reconciled only the first, every day, so
  download_mode was never checked and the class never started new work.
- form_factor (started 12-01) and pinout (12-03) never got a PR; rw.exhausted said so, but nothing settled them.
The demand job's resolver pass now (i) reconciles EVERY live resolver item, and (ii) settles a resolver receipt
with no PR, no remote branch and an exhausted research window as `abandoned`, through jr/work_record.py."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import demand_broker
import demand_run
import research_work as rw

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "demand"
QUEUE = json.loads((FIX / "research-queue-2026-12-05.json").read_text(encoding="utf-8"))
RECEIPTS = json.loads((FIX / "work-receipts-2026-12-05.json").read_text(encoding="utf-8"))
SLUG = "fcavalcantirj/esp-atlas"
TODAY = "2026-12-05"
NOW = datetime(2026, 12, 5, 11, 15, tzinfo=timezone.utc)
MINED = "1951a074" + "0" * 32
DIMS, DOWNLOAD = "resolver-0cc6631792bcf99e9934f54b", "resolver-997b68a379143d15090ef38a"
FORM, PINOUT = "resolver-b7dbcf64741062388fc3713b", "resolver-1d1127c7d0ee8233d01a8427"
MERGED = {DIMS: ("https://github.com/fcavalcantirj/esp-atlas/pull/2204", "7b7ccc5499162bfc7c375c098213abcc182b6cde",
                 "2026-12-04T21:55:14Z"),
          DOWNLOAD: ("https://github.com/fcavalcantirj/esp-atlas/pull/2253", "b97a189f26fdeb9f6ba58e047ca213ab7cbe68fb",
                     "2026-12-04T21:38:31Z")}


def pair(tmp_path, receipts=RECEIPTS) -> Path:
    d = tmp_path / "docs" / "demand"
    d.mkdir(parents=True)
    (d / "research-queue.json").write_text(json.dumps(QUEUE, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (d / "work-receipts.json").write_text(json.dumps(receipts, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return d


def gh_fake(remote_branches=(), branch_prs=None):
    """matching-refs answers `remote_branches`; `pr list --head` answers the merged PRs of the two linked items
    (plus `branch_prs`); `pr view` answers MERGED with the merge commit."""
    by_branch = {rw.branch_for(k): [{"number": int(u.rsplit("/", 1)[1]), "url": u, "state": "MERGED",
                                     "headRefName": rw.branch_for(k)}] for k, (u, _s, _t) in MERGED.items()}
    by_branch.update(branch_prs or {})
    calls = []

    def gh(*args):
        calls.append(args)
        if args[0] == "api" and "matching-refs" in args[1]:
            refs = [{"ref": f"refs/heads/{b}"} for b in remote_branches]
            return SimpleNamespace(returncode=0, stdout=json.dumps(refs), stderr="")
        if args[:3] == ("pr", "list", "--head"):
            return SimpleNamespace(returncode=0, stdout=json.dumps(by_branch.get(args[3], [])), stderr="")
        if args[:2] == ("pr", "view"):
            url = args[2]
            for u, sha, at in MERGED.values():
                if u == url:
                    return SimpleNamespace(returncode=0, stdout=json.dumps(
                        {"url": u, "state": "MERGED", "mergeCommit": {"oid": sha}, "mergedAt": at}), stderr="")
        if args[:2] == ("pr", "create"):
            return SimpleNamespace(returncode=0, stdout="https://github.com/fcavalcantirj/esp-atlas/pull/9999\n", stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr=f"unexpected gh {args}")
    gh.calls = calls
    return gh


def git_fake(gained=()):
    """`git show <ref>:<path>`: a board carries download_mode on HEAD when listed in `gained`, never at a merge."""
    def git(*args):
        if args[0] == "show":
            ref, path = args[1].split(":", 1)
            board = path.split("/")[3]
            extra = ("download_mode:\n  mode: manual\n  steps: Hold BOOT, press RESET\n"
                     if ref == "HEAD" and board in gained else "")
            return SimpleNamespace(returncode=0, stderr="",
                                   stdout=f"---\nid: {board}\ntype: board\nbrand: adafruit\nname: {board}\n{extra}---\n\nB.\n")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return git


def run_pass(d, *, gh=None, git=None, today=TODAY):
    writes: dict = {}
    outs = demand_broker.resolver_pass(d, {"date": today, "items": []}, gh=gh or gh_fake(), today=today,
                                       repo_slug=SLUG, git=git or git_fake(), mined_revision=MINED, now=NOW,
                                       writes=writes)
    return outs, writes


def states(d) -> dict:
    doc = json.loads((d / "work-receipts.json").read_text(encoding="utf-8"))
    return {r["key"]: r for r in doc["receipts"] if r["key"].startswith("resolver-")}


def test_the_fixture_is_mains_pair_on_the_morning_of_the_proof():
    rows = {r["key"]: r for r in RECEIPTS["receipts"] if r["key"].startswith("resolver-")}
    assert set(rows) == {DIMS, DOWNLOAD, FORM, PINOUT} and {r["state"] for r in rows.values()} == {"reserved"}
    assert rw.exhausted(rows[FORM], TODAY) and rw.exhausted(rows[PINOUT], TODAY)


def test_exhausted_resolver_work_with_no_remote_trace_is_settled_abandoned_through_work_record(tmp_path):
    d = pair(tmp_path)
    outs, writes = run_pass(d)
    s = states(d)
    for key, started in ((FORM, "2026-12-01"), (PINOUT, "2026-12-03")):
        assert s[key]["state"] == "abandoned", key
        assert s[key]["resolution"] == {
            "status": "abandoned", "closed_on": TODAY, "evidence": {"settled_by": "jr/work_record.py"},
            "reason": f"research window over: no PR in 2 UTC days (started {started})"}
    queue = json.loads((d / "research-queue.json").read_text(encoding="utf-8"))["candidates"]
    assert queue[FORM]["status"] == queue[PINOUT]["status"] == rw.STATUS_CLOSED
    assert queue[FORM]["history"][-1]["event"] == "closed" and queue[FORM]["history"][-1]["work"] == FORM
    assert {o.closed for o in outs if o.closed} >= {FORM, PINOUT}
    assert writes["work-receipts.json"] == (d / "work-receipts.json").read_bytes()      # the run lands its own bytes
    assert writes["research-queue.json"] == (d / "research-queue.json").read_bytes()


def test_every_live_resolver_item_is_reconciled_and_a_pending_one_blocks_nothing(tmp_path):
    d = pair(tmp_path)
    outs, _ = run_pass(d)
    pending = [o for o in outs if o.action == rw.RECONCILE and not o.closed]
    assert {o.key for o in pending} == {DIMS, DOWNLOAD}                 # both checked, not only the first
    assert all("PENDING" in o.reason or "gained" in o.reason or "resolver_live" in o.reason for o in pending), \
        [o.reason for o in pending]
    s = states(d)
    assert s[DIMS]["state"] == s[DOWNLOAD]["state"] == "reserved"


def test_the_second_item_delivers_even_while_the_first_stays_pending(tmp_path):
    d = pair(tmp_path)
    boards = next(r for r in RECEIPTS["receipts"] if r["key"] == DOWNLOAD)["resolver"]["boards"]
    outs, _ = run_pass(d, git=git_fake(gained=boards[:3]))
    s = states(d)
    assert s[DOWNLOAD]["state"] == "delivered" and s[DIMS]["state"] == "reserved"
    assert any(o.closed == DOWNLOAD and o.resolution == "delivered" for o in outs)


def test_a_receipt_with_a_remote_branch_or_a_pr_is_never_abandoned(tmp_path):
    d = pair(tmp_path)
    run_pass(d, gh=gh_fake(remote_branches=[rw.branch_for(FORM)],
                           branch_prs={rw.branch_for(PINOUT): [{"number": 9, "url": "https://github.com/o/r/pull/9",
                                                                "state": "OPEN", "headRefName": rw.branch_for(PINOUT)}]}))
    s = states(d)
    assert s[FORM]["state"] == "reserved" and s[PINOUT]["state"] == "reserved"


def test_an_incomplete_remote_listing_abandons_nothing(tmp_path):
    d = pair(tmp_path)
    gh = gh_fake()

    def broken(*args):
        if args[0] == "api":
            return SimpleNamespace(returncode=1, stdout="", stderr="boom")
        return gh(*args)
    run_pass(d, gh=broken)
    s = states(d)
    assert s[FORM]["state"] == "reserved" and s[PINOUT]["state"] == "reserved"


def test_a_live_window_is_not_abandoned(tmp_path):
    d = pair(tmp_path)
    run_pass(d, today="2026-12-04")             # pinout started 12-03: one day in
    s = states(d)
    assert s[PINOUT]["state"] == "reserved" and s[FORM]["state"] == "abandoned"


def test_a_settled_vendor_field_is_free_for_a_new_item():
    receipts = copy.deepcopy(RECEIPTS["receipts"])
    queue = copy.deepcopy(QUEUE)
    for r in receipts:
        if r["key"] == FORM:
            r["state"] = "abandoned"
            queue["candidates"][FORM] = {**copy.deepcopy(r["candidate"]), "status": rw.STATUS_CLOSED}
    row = {"vendor": "adafruit", "field": "form_factor", "missing": 3, "records": 26,
           "boards": ["adafruit-sparkle-motion"], "demand_impressions": 0, "ranks_poorly": 0}
    report = {"version": 1, "date": "2026-12-05", "complete": True, "records": [row]}
    view = demand_broker.intake(queue, {"date": TODAY, "items": []}, receipts=receipts, resolver_report=report,
                                new_resolver=True)
    fresh = [k for k, c in view["candidates"].items() if c.get("source") == rw.SOURCE_RESOLVER
             and c.get("status") != rw.STATUS_CLOSED and c["resolver"]["field"] == "form_factor"]
    assert len(fresh) == 1 and fresh[0] != FORM


def test_plan_work_skips_reconciled_work_named_in_skip():
    receipts = RECEIPTS["receipts"]
    view = demand_broker.intake(QUEUE, {"date": TODAY, "items": []}, receipts=receipts)
    plan = rw.plan_work(view, receipts, TODAY, remote_complete=True, source_class=rw.CLASS_RESOLVER)
    assert plan.action == rw.RECONCILE and plan.work.key == DIMS
    plan = rw.plan_work(view, receipts, TODAY, remote_complete=True, source_class=rw.CLASS_RESOLVER,
                        skip=frozenset({DIMS}))
    assert plan.action == rw.RECONCILE and plan.work.key == DOWNLOAD


def test_the_demand_job_runs_the_resolver_pass(monkeypatch, tmp_path):
    seen = {}

    def fake(demand_dir, snap, **kw):
        seen.update(kw, dir=demand_dir)
        return [demand_broker.Outcome(rw.NOOP, "nothing", "")]
    monkeypatch.setattr(demand_broker, "resolver_pass", fake)
    d = demand_run.Decision({"date": TODAY, "items": []}, False, "x")
    d.base = {"research-queue.json": None, "work-receipts.json": None}
    line = demand_run._resolver_work(tmp_path, d, gh_fake(), NOW, SLUG, git=git_fake(), mined_revision=MINED,
                                     fetch=None, new_resolver=True)
    assert seen["dir"] == tmp_path / "docs/demand" and seen["new_resolver"] is True and "nothing" in line


def test_after_an_earlier_pass_closed_an_item_the_resolver_pass_only_plans(tmp_path):
    d = pair(tmp_path)
    writes: dict = {}
    outs = demand_broker.resolver_pass(d, {"date": TODAY, "items": []}, gh=gh_fake(), today=TODAY, repo_slug=SLUG,
                                       git=git_fake(), mined_revision=MINED, now=NOW, writes=writes, close=False)
    assert len(outs) == 1 and not outs[0].closed and not writes
    assert {r["state"] for r in states(d).values()} == {"reserved"}


def test_one_demand_job_run_on_mains_pair_lands_the_end_state(tmp_path):
    """The natural run, offline: demand_run.run over main's pair of 2026-12-05, no gains yet."""
    from test_demand_broker import REAL_SNAPSHOT, snapshot_miner, staged, without_unresolved
    from test_demand_run import git_ok
    root = tmp_path
    board = root / "data/boards/vendor/example/board.md"
    board.parent.mkdir(parents=True)
    board.write_text("---\nid: example\nname: ES3C28P\n---\n")
    pair(root)
    git, base = git_ok(), git_fake()

    def both(*args):                       # board reads answer from the fake tree, the rest from git_ok
        return base(*args) if args[0] == "show" else git(*args)
    both.calls = getattr(git, "calls", None)
    snap = {**without_unresolved(REAL_SNAPSHOT), "date": TODAY}
    result = demand_run.run(now=NOW, root=root, repo_slug=SLUG, python="/venv/bin/python", git=both, gh=gh_fake(),
                            miner=snapshot_miner(snap, queue=QUEUE))
    assert not result.aborted, result.line()
    s = states(root / "docs/demand")
    assert {k: s[k]["state"] for k in (DIMS, DOWNLOAD, FORM, PINOUT)} == {
        DIMS: "reserved", DOWNLOAD: "reserved", FORM: "abandoned", PINOUT: "abandoned"}, result.line()
    assert {"docs/demand/work-receipts.json", "docs/demand/research-queue.json"} <= set(staged(git)), result.line()
