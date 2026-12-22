"""Dead-source work (class `dead_source`, SPEC-demand-work-consumer.md "Dead-source work"): a record whose cited url
was DEAD on two consecutive daily runs becomes one fix item; one new item a day; exhausted work is settled
`abandoned` by the pass itself; an abandoned or rejected record waits out the reopen window; the closure re-checks
every cited url of the record AS MERGED and settles only through research_work.verify_resolution. Offline: the
report is a fixture, gh/git are fakes, the page getter is a dict, nothing reaches the network."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import demand_broker as broker
import demand_closure
import demand_run
import kinds
import relay
import research_work as rw
import source_run
import work_record
from test_demand_broker import REAL_QUEUE, REAL_SNAPSHOT, SLUG, gh_remote, snapshot_miner, staged, without_unresolved
from test_demand_run import git_ok

DAY = "2026-12-12"
NOW = datetime(2026, 12, 12, 11, 15, tzinfo=timezone.utc)
SNAP = without_unresolved(REAL_SNAPSHOT)
REC = "data/boards/waveshare/waveshare-esp32-s3-rlcd-42/board.md"
REC2 = "data/boards/waveshare/waveshare-esp32-s3-touch-lcd-349/board.md"
ID, ID2 = "waveshare-esp32-s3-rlcd-42", "waveshare-esp32-s3-touch-lcd-349"
ASSET = "https://docs.waveshare.com/assets/images/ESP32-S3-RLCD-4.2-IntfIntro-e8c3.webp"
ASSET2 = "https://docs.waveshare.com/assets/images/ESP32-S3-Touch-LCD-3.49-IntfIntro-77aa.webp"
ROW = {"record": REC, "id": ID, "dead": [{"field": "images.pinout", "url": ASSET, "detail": "HTTP 404"}]}
ROW2 = {"record": REC2, "id": ID2, "dead": [{"field": "images.pinout", "url": ASSET2, "detail": "HTTP 404"}]}


def report(rows=(ROW, ROW2), date=DAY, complete=True):
    return {"version": 1, "date": date, "complete": complete, "records": [copy.deepcopy(r) for r in rows],
            "dead": [{"url": d["url"], "detail": d["detail"], "records": [r["record"]]} for r in rows for d in r["dead"]],
            "counts": {"urls": 1063, "checked": 1063, "dead": len(rows), "inconclusive": 16, "listed": len(rows),
                       "records": len(rows)}}


def prov(row=ROW, date=DAY):
    return {**copy.deepcopy(row), "report_date": date}


def key(row=ROW, date=DAY):
    return rw.dead_source_key(prov(row, date))


def pair(tmp_path, rep=None, queue=None):
    d = tmp_path / "docs" / "demand"
    d.mkdir(parents=True, exist_ok=True)
    (d / "research-queue.json").write_text(json.dumps(queue or {"version": 1, "reopen_after_days": 30,
                                                                 "candidates": {}}))
    if rep is not False:
        (d / broker.SOURCE_REPORT_NAME).write_text(json.dumps(rep or report()))
    return d


def run_pass(d, *, today=DAY, gh=None, new_source=True, close=True):
    writes: dict = {}
    outs = broker.dead_source_pass(d, SNAP, gh=gh or gh_remote(), today=today, repo_slug=SLUG, now=NOW,
                                   writes=writes, new_source=new_source, close=close)
    return outs, writes


def receipts(d):
    p = d / broker.RECEIPTS_NAME
    return json.loads(p.read_text())["receipts"] if p.exists() else []


def started(outs):
    return [o.key for o in outs if o.action == rw.START and o.receipts_changed]


# --- identity ------------------------------------------------------------------------------------------------

def test_the_class_the_key_the_kind_and_the_shapes_the_launcher_and_relay_read():
    assert rw.SOURCE_DEAD == "source_check" and rw.KIND_CATALOG_SOURCE == "catalog_source"
    assert rw.class_of(rw.SOURCE_DEAD) == rw.CLASS_DEAD_SOURCE and rw.CLASS_DEAD_SOURCE in rw.CLASSES
    assert rw.class_of(rw.SOURCE_QUOTE) == rw.CLASS_HYGIENE                  # the quote class is untouched
    assert rw.default_verification_kind({"source": rw.SOURCE_DEAD}) == rw.KIND_CATALOG_SOURCE
    k = key()
    assert k.startswith("dead-") and len(k) == len("dead-") + 24 and rw.safe_key(k)
    assert key(ROW, "2026-12-13") != k                                     # a later lifecycle is a new key
    assert rw.dead_source_term(prov()) == f"dead source {ID}"
    assert kinds.kind_of(rw.branch_for(k)) == "research"                   # the demand canary's kind: kinds.py unchanged
    assert relay.work_class({"source": rw.SOURCE_DEAD, "state": "reserved"}) == "dead_source"
    ok, unsafe = work_record.launchable(json.dumps({"receipts": [{"key": k, "branch": rw.branch_for(k)}]}))
    assert ok == [(k, rw.branch_for(k))] and unsafe == []


def test_an_unreadable_provenance_is_refused():
    good = prov()
    assert rw.readable_dead_source_provenance(good)
    dead = good["dead"][0]
    for bad in ({**good, "extra": 1}, {**good, "report_date": "20261212"}, {**good, "id": " "},
                {**good, "record": "docs/x.md"}, {**good, "record": "data/boards/x/y/board.json"},
                {**good, "dead": []}, {**good, "dead": [{**dead, "url": "ftp://x"}]},
                {**good, "dead": [{**dead, "detail": ""}]}, {**good, "dead": [{**dead, "field": None}]},
                {**good, "dead": [{**dead, "extra": 1}]}):
        assert not rw.readable_dead_source_provenance(bad), bad


# --- the pass: one new item a day ----------------------------------------------------------------------------

def test_a_complete_report_starts_one_item_a_day_in_report_order(tmp_path):
    d = pair(tmp_path)
    outs, writes = run_pass(d)
    assert started(outs) == [key(ROW)]
    r = receipts(d)[0]
    assert rw._readable_receipt(r) and r["source"] == rw.SOURCE_DEAD and r["term"] == f"dead source {ID}"
    assert r["dead_source"] == prov() and r["candidate"]["dead_source"] == prov() and r["phase"] == rw.PHASE_RESEARCH
    assert "window" not in r and "metrics" not in r and r["branch"] == rw.branch_for(key()) and r["started_on"] == DAY
    assert r["provenance"]["snapshot"] == f"docs/demand/{broker.SOURCE_REPORT_NAME}"
    assert writes["work-receipts.json"] == (d / broker.RECEIPTS_NAME).read_bytes()
    again, _ = run_pass(d)                                                  # the same day: the daily cap
    assert started(again) == [] and len(receipts(d)) == 1


def test_an_incomplete_absent_or_unasked_report_starts_nothing(tmp_path):
    d = pair(tmp_path / "a", rep=report(complete=False))
    assert started(run_pass(d)[0]) == [] and receipts(d) == []
    d = pair(tmp_path / "b", rep=False)
    outs, _ = run_pass(d)
    assert started(outs) == [] and "source report unreadable or absent" in outs[-1].reason
    d = pair(tmp_path / "c")
    assert started(run_pass(d, new_source=False)[0]) == []


def test_a_record_with_open_work_is_never_reserved_twice_even_on_a_later_report(tmp_path):
    d = pair(tmp_path, rep=report(rows=(ROW,)))
    run_pass(d)
    (d / broker.SOURCE_REPORT_NAME).write_text(json.dumps(report(rows=(ROW,), date="2026-12-14")))
    outs, _ = run_pass(d, today="2026-12-13")                              # live, no PR: resumed, nothing new
    assert started(outs) == [] and [r["key"] for r in receipts(d)] == [key()]
    view = broker.intake(json.loads((d / "research-queue.json").read_text()), SNAP, receipts=receipts(d),
                         source_report=report(rows=(ROW,), date="2026-12-14"), new_source=True, today="2026-12-13")
    assert [k for k, c in view["candidates"].items() if c.get("source") == rw.SOURCE_DEAD] == [key()]


def test_a_pending_merged_item_never_holds_the_class(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    nxt = "2026-12-13"
    work_record.adopt(d, key(), today=nxt)
    work_record.validate(d, key(), {"validated_by": "fixture", "primary_sources": ["https://docs.waveshare.com/x"],
                                    "expected_ids": [ID]}, today=nxt)
    work_record.link(d, key(), "https://github.com/fcavalcantirj/esp-atlas/pull/3100", today=nxt)
    outs, _ = run_pass(d, today=nxt)                                       # its PR is unreadable here: pending
    assert outs[0].action == rw.RECONCILE and outs[0].key == key()
    assert started(outs) == [key(ROW2)]


def test_exhausted_work_with_no_remote_trace_is_settled_abandoned_by_the_pass_and_held(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    later = "2026-12-14"                                                   # two UTC days: the window is over
    (d / broker.SOURCE_REPORT_NAME).write_text(json.dumps(report(date=later)))   # ROW listed again, new date
    outs, _ = run_pass(d, today=later)
    first = {r["key"]: r for r in receipts(d)}[key()]
    assert first["state"] == "abandoned"
    assert first["resolution"]["reason"] == f"research window over: no PR in 2 UTC days (started {DAY})"
    queue = json.loads((d / "research-queue.json").read_text())["candidates"]
    assert queue[key()]["status"] == rw.STATUS_CLOSED
    assert started(outs) == [key(ROW2, later)]                             # ROW held for the reopen window


def test_a_receipt_with_a_remote_branch_is_never_abandoned(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    gh = gh_remote(refs=json.dumps([{"ref": f"refs/heads/{rw.branch_for(key())}"}]))
    run_pass(d, today="2026-12-14", gh=gh)
    assert {r["key"]: r["state"] for r in receipts(d)}[key()] == "reserved"


def test_after_an_earlier_pass_closed_an_item_the_pass_settles_and_closes_nothing(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    outs, _ = run_pass(d, today="2026-12-14", close=False)                # exhausted, but this pass settles nothing
    assert not any(o.closed for o in outs) and len(outs) == 1                # one plan, as the resolver pass
    assert {r["key"]: r["state"] for r in receipts(d)}[key()] == "reserved"


def test_a_live_dead_source_receipt_is_no_orphan_for_the_other_classes(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    for cls in (rw.CLASS_SEARCH, rw.CLASS_PAM, rw.CLASS_HYGIENE, rw.CLASS_RESOLVER, rw.CLASS_UNIVERSE):
        out = broker.reserve(d, SNAP, gh=gh_remote(), today="2026-12-13", repo_slug=SLUG, new_pam=False,
                             source_class=cls, close=False)
        assert out.action != rw.DEFER or "matches no open candidate" not in out.reason, (cls, out.reason)
        assert not (out.action == rw.START and out.key.startswith("dead-")), cls


# --- intake: never twice, the reopen hold --------------------------------------------------------------------

def closed(row, status, closed_on, date="2026-10-01"):
    p = prov(row, date)
    outcome = ({"status": status, "reason": "fixture"} if status != "delivered"
               else {"pr_url": "https://github.com/o/r/pull/1", "verification_kind": rw.KIND_CATALOG_SOURCE})
    return rw.dead_source_key(p), {"term": rw.dead_source_term(p), "source": rw.SOURCE_DEAD, "status": rw.STATUS_CLOSED,
                                   "first_seen": date, "history": [], "linked_work": [], "dead_source": p,
                                   "outcome": outcome, "closed_on": closed_on}


def view_keys(queue):
    view = broker.intake(queue, SNAP, receipts=[], source_report=report(), new_source=True, today=DAY)
    return [k for k, c in view["candidates"].items() if c.get("source") == rw.SOURCE_DEAD and c.get("status") != rw.STATUS_CLOSED]


def test_an_abandoned_or_rejected_record_waits_out_the_reopen_window_and_a_delivered_one_does_not():
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed(ROW, "abandoned", "2026-11-20")])}
    assert view_keys(q) == [key(ROW2)]                                     # 22 days ago: held
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed(ROW, "rejected", "2026-11-11")])}
    assert view_keys(q) == [key(ROW), key(ROW2)]                           # 31 days ago: a new lifecycle, a new key
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed(ROW, "delivered", "2026-12-11")])}
    assert view_keys(q) == [key(ROW), key(ROW2)]                           # delivered, then dead again: new work
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed(ROW, "abandoned", "not-a-date")])}
    assert key(ROW) not in view_keys(q)                                    # an unreadable date holds


# --- the executor's write path ---------------------------------------------------------------------------------

def test_work_record_adopts_validates_checks_and_settles_a_dead_source_item(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    assert work_record.adopt(d, key(), today=DAY)["dead_source"] == prov()
    v = work_record.validate(d, key(), {"validated_by": "fixture", "primary_sources": ["https://docs.waveshare.com/x"],
                                        "expected_ids": [ID]}, today=DAY)
    assert v["validation"]["verification_kind"] == rw.KIND_CATALOG_SOURCE
    assert work_record.check(d, today=DAY)["problems"] == []
    work_record.settle(d, key(), state="abandoned", reason="no official replacement: fixture", today=DAY)
    assert json.loads((d / "research-queue.json").read_text())["candidates"][key()]["status"] == rw.STATUS_CLOSED


# --- the closure: every cited url of the record AS MERGED, through verify_resolution ---------------------------

MERGE, MINED = "b" * 40, "c" * 40
PR = "https://github.com/fcavalcantirj/esp-atlas/pull/3100"
SHOP = "https://www.waveshare.com/esp32-s3-rlcd-4.2.htm"
PAGE = "https://docs.waveshare.com/ESP32-S3-RLCD-4.2"
NEW = "https://docs.waveshare.com/assets/images/ESP32-S3-RLCD-4.2-HW-0f1e.webp"
MERGED_RECORD = f"""---
id: {ID}
type: board
brand: waveshare
name: Waveshare ESP32-S3-RLCD-4.2
soc: esp32-s3
images:
  pinout: {NEW}
sources:
- field: '*'
  url: {SHOP}
  verified: '2026-09-07'
- field: getting_started
  url: {PAGE}
  verified: '2026-09-13'
- field: images.pinout
  url: {NEW}
  verified: '2026-12-12'
---

Body.
"""


def linked():
    p, k = prov(), key()
    term = rw.dead_source_term(p)
    new = {"term": term, "source": rw.SOURCE_DEAD, "status": rw.STATUS_NEW, "first_seen": DAY, "history": [],
           "linked_work": [], "snapshot": f"docs/demand/{broker.SOURCE_REPORT_NAME}", "dead_source": p}
    cand = {**copy.deepcopy(new), "status": rw.STATUS_LINKED, "linked_work": [PR],
            "validation": {"identity_verified": True, "term_key": rw.term_key(term), "validated_by": "fixture",
                           "verified_on": DAY, "primary_sources": [PAGE], "expected_ids": [ID], "forbidden_ids": [],
                           "verification_kind": rw.KIND_CATALOG_SOURCE}}
    receipt = {"key": k, "branch": rw.branch_for(k), "term": term, "phase": rw.PHASE_AUTHOR, "state": "reserved",
               "started_on": DAY, "source": rw.SOURCE_DEAD, "dead_source": p, "candidate": new,
               "linked_work": [PR], "pr_url": PR}
    return {"version": 1, "reopen_after_days": 30, "candidates": {k: cand}}, [receipt]


def gh_merged(*args):
    if args[:3] == ("pr", "view", PR):
        return SimpleNamespace(returncode=0, stdout=json.dumps({"url": PR, "state": "MERGED",
                                                                "mergedAt": f"{DAY}T09:00:00Z",
                                                                "mergeCommit": {"oid": MERGE}}))
    return SimpleNamespace(returncode=1, stdout="")


def git_at_merge(text=MERGED_RECORD, ancestor=True):
    def git(*args):
        if args == ("show", f"{MERGE}:{REC}"):
            return SimpleNamespace(returncode=0 if text else 128, stdout=text or "", stderr="")
        if args == ("merge-base", "--is-ancestor", MERGE, MINED):
            return SimpleNamespace(returncode=0 if ancestor else 1, stdout="", stderr="")
        raise AssertionError(args)
    return git


def getter(pages):
    def fetch(url):
        answer = pages.get(url, (200, b"ok"))
        if isinstance(answer, BaseException):
            raise answer
        return answer
    return fetch


def resolve(fetch=getter({}), git=None):
    queue, recs = linked()
    return demand_closure.resolve(queue, recs, key(), SNAP, gh=gh_merged, git=git or git_at_merge(),
                                  mined_revision=MINED, today=DAY, now=NOW, fetch=fetch)


def test_every_cited_url_alive_at_the_merge_delivers_through_verify_resolution():
    closure = resolve(getter({SHOP: (403, b"")}))                          # a bot wall is ALIVE by the script's rule
    assert closure.status == "delivered", closure.reason
    settled = closure.receipts[0]
    assert settled["state"] == "delivered" and settled["resolution"]["evidence"]["verification_kind"] == rw.KIND_CATALOG_SOURCE
    cand = closure.queue["candidates"][key()]
    assert cand["status"] == rw.STATUS_CLOSED and cand["outcome"]["verdict"] == "PASS"


def test_the_receipt_carries_query_and_contains_merge_for_the_shared_rules():
    queue, _ = linked()
    pr = demand_closure.read_pr(gh_merged, PR)
    rec, why = demand_closure.observe(queue["candidates"][key()], pr, SNAP, mined_revision=MINED, git=git_at_merge(),
                                      now=NOW, fetch=getter({}))
    assert why == "" and rec["kind"] == rw.KIND_CATALOG_SOURCE and rec["query"] == f"dead source {ID}"
    assert rec["contains_merge"] is True and rec["merge_sha"] == MERGE and rec["record"] == REC and rec["id"] == ID
    assert rec["verdict"] == "PASS" and {u["url"] for u in rec["urls"]} == {SHOP, PAGE, NEW}
    assert all(u["status"] == "ALIVE" for u in rec["urls"])


def test_a_url_still_dead_at_the_merge_stays_pending_and_names_it():
    closure = resolve(getter({NEW: (404, b"")}))
    assert closure.status == "pending" and "FAIL" in closure.reason and NEW in closure.reason


def test_a_url_that_does_not_answer_is_inconclusive_and_pending():
    for answer in ((503, b""), OSError("timed out")):
        closure = resolve(getter({PAGE: answer}))
        assert closure.status == "pending" and "INCONCLUSIVE" in closure.reason and PAGE in closure.reason


def test_no_getter_an_unreadable_record_or_a_merge_main_lacks_never_delivers():
    assert "none is invented" in resolve(fetch=None).reason
    assert resolve(git=git_at_merge(text="")).status == "pending"
    closure = resolve(git=git_at_merge(ancestor=False))
    assert closure.status == "pending" and "revision containing this merge" in closure.reason


# --- the relay's shape -----------------------------------------------------------------------------------------

def test_the_relay_allows_exactly_the_record_and_the_demand_pair():
    r = {"source": rw.SOURCE_DEAD, "state": "reserved", "dead_source": prov(), "key": key()}
    ok = [("M", REC), ("M", "docs/demand/work-receipts.json"), ("M", "docs/demand/research-queue.json")]
    assert relay.path_problems("dead_source", ok, r) == []
    assert relay.path_problems("dead_source", ok + [("M", REC2)], r)
    assert relay.path_problems("dead_source", ok + [("A", "data/boards/waveshare/new/board.md")], r)
    assert relay.path_problems("dead_source", [("D", REC), ("M", "docs/demand/work-receipts.json")], r)
    assert relay.title_for("dead_source", key(), r) == f"fix(catalog): {ID} dead sources (demand work {key()})"


# --- the demand job --------------------------------------------------------------------------------------------

def tree(root):
    d = root / "docs/demand"
    d.mkdir(parents=True)
    (d / "research-queue.json").write_text(json.dumps(REAL_QUEUE, indent=1))
    return root


def source_updated(rows=(ROW,), complete=True, order=None):
    def refresh(wt_path, *, now):
        if order is not None:
            order.append("source_refresh")
        doc = report(rows=rows, date=now.date().isoformat(), complete=complete)
        target = wt_path / source_run.STATE_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(doc))
        return source_run.RefreshResult("updated", changed_paths=(source_run.STATE_PATH,), counts=doc["counts"],
                                        complete=complete)
    return refresh


def source_deferred(wt_path, *, now):
    return source_run.RefreshResult("deferred", error="controlled source failure")


def run(root, **kw):
    kw.setdefault("git", git_ok())
    kw.setdefault("gh", gh_remote())
    kw.setdefault("miner", snapshot_miner(SNAP))
    return demand_run.run(now=NOW, root=root, repo_slug=SLUG, python="/venv/bin/python", **kw)


def mine(root):
    p = root / "docs/demand/work-receipts.json"
    return [r for r in (json.loads(p.read_text())["receipts"] if p.exists() else []) if r.get("source") == rw.SOURCE_DEAD]


def test_a_complete_report_reserves_one_dead_source_item_and_lands_the_report(tmp_path):
    root, git = tree(tmp_path), git_ok()
    result = run(root, git=git, source_refresh=source_updated())
    assert result.published and not result.aborted, result.line()
    assert source_run.STATE_PATH in set(staged(git)) and "docs/demand/work-receipts.json" in set(staged(git))
    assert [r["key"] for r in mine(root)] == [rw.dead_source_key(prov(ROW, NOW.date().isoformat()))]
    assert "sources updated: 1 record(s) with a twice-dead url" in result.line() and result.work.count("then") == 5


def test_the_report_is_refreshed_before_the_hygiene_pass_and_the_class_runs_sixth(tmp_path, monkeypatch):
    order, real = [], broker.reserve

    def spy(*args, **kw):
        order.append(kw.get("source_class"))
        return real(*args, **kw)
    monkeypatch.setattr(demand_run.demand_broker, "reserve", spy)
    run(tree(tmp_path), source_refresh=source_updated(order=order))
    assert order.index("source_refresh") < order.index(rw.CLASS_HYGIENE)
    assert order[-1] == rw.CLASS_DEAD_SOURCE and order.count(rw.CLASS_DEAD_SOURCE) >= 1
    assert max(i for i, c in enumerate(order) if c == rw.CLASS_UNIVERSE) < order.index(rw.CLASS_DEAD_SOURCE)


def test_an_incomplete_report_lands_but_starts_no_dead_source_work(tmp_path):
    root, git = tree(tmp_path), git_ok()
    result = run(root, git=git, source_refresh=source_updated(complete=False))
    assert result.published and source_run.STATE_PATH in set(staged(git)) and mine(root) == []
    assert "incomplete: no new dead-source work" in result.line()


def test_a_deferred_source_check_never_blocks_the_rest(tmp_path):
    root = tree(tmp_path)
    result = run(root, source_refresh=source_deferred)
    assert not result.aborted and "sources deferred" in result.line() and mine(root) == []


def test_main_wires_the_daily_source_report(monkeypatch):
    seen = {}

    def fake_run(**kw):
        seen.update(kw)
        return demand_run.RunResult(date=DAY, reason="fixture")
    monkeypatch.setattr(demand_run, "run", fake_run)
    demand_run.main([])
    assert seen["source_refresh"] is source_run.refresh_worktree


# --- every class closes its own work (SPEC "Every class closes its own work", 2026-12-22) ----------------------------


def test_a_merged_dead_source_item_closes_in_the_run_even_after_an_earlier_pass_closed(tmp_path, monkeypatch):
    # 2026-12-21/22: the universe pass (fifth) closed an item, so the dead-source pass (sixth) only planned and never
    # verified #2920 or #3013. A run now lets each class close its own verified work, and the run lands every closure.
    from test_demand_run import Proc
    queue, recs = linked()
    k = key()
    root = tree(tmp_path)
    (root / "docs/demand/work-receipts.json").write_text(json.dumps({"version": 1, "receipts": recs}, indent=1))
    mined = {**copy.deepcopy(REAL_QUEUE)}
    mined["candidates"] = {**mined["candidates"], **queue["candidates"]}
    base_git = git_ok()

    def git(*args):
        norm = args[2:] if args[:1] == ("-C",) else args
        if norm == ("show", f"{MERGE}:{REC}"):
            return Proc(returncode=0, stdout=MERGED_RECORD, stderr="")
        if norm[:3] == ("merge-base", "--is-ancestor", MERGE):
            return Proc(returncode=0, stdout="", stderr="")
        return base_git(*args)
    git.calls = base_git.calls
    base_gh = gh_remote()

    def gh(*args):
        return gh_merged(*args) if args[:3] == ("pr", "view", PR) else base_gh(*args)
    gh.calls = base_gh.calls

    def universe_closed(*a, **kw):                                       # the fifth pass closes one of its own
        return [broker.Outcome(action=rw.RECONCILE, key="universe-0", reason="existing work", closed="universe-0",
                               resolution="delivered")]
    monkeypatch.setattr(demand_run.demand_broker, "universe_pass", universe_closed)
    result = demand_run.run(now=NOW, root=root, repo_slug=SLUG, python="/venv/bin/python", git=git, gh=gh,
                            miner=snapshot_miner(SNAP, queue=mined), fetch=getter({SHOP: (403, b"")}))
    assert result.published and not result.aborted, result.line()
    assert f"closed {k} (delivered)" in result.work, result.work
    landed = json.loads((root / "docs/demand/research-queue.json").read_text())["candidates"][k]
    assert landed["status"] == rw.STATUS_CLOSED and landed["outcome"]["verdict"] == "PASS"
    assert {"docs/demand/research-queue.json", "docs/demand/work-receipts.json"} <= set(staged(git))
