"""Universe work (class `universe`, SPEC-demand-work-consumer.md "Universe work"): a registry board the catalog
lacks becomes one board item; no daily cap, at most UNIVERSE_MAX_LIVE live at once; a live item never holds the
class; an abandoned or rejected board waits out the reopen window, a delivered one never comes back. Offline: the
lead state is a fixture, gh is a recorder, nothing reaches the network."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone

import demand_broker as broker
import demand_run
import kinds
import relay
import research_work as rw
import universe_leads
import work_record
from test_demand_broker import REAL_SNAPSHOT, SLUG, gh_remote, without_unresolved

DAY = "2026-12-12"
NOW = datetime(2026, 12, 12, 11, 15, tzinfo=timezone.utc)
SNAP = without_unresolved(REAL_SNAPSHOT)
PIO = "https://github.com/pioarduino/platform-espressif32/blob/32f6/boards/"
REGISTRY = {"name": "pioarduino boards/*.json", "repo": "pioarduino/platform-espressif32", "ref": "32f6",
            "url": "https://github.com/pioarduino/platform-espressif32/tree/32f6/boards", "fetched": "2026-09-07"}


def lead(i, *, name=None, entries=None):
    k = f"pioarduino:board_{i}"
    return {"source_key": k, "entries": entries or [k], "name_hint": name or f"Acme Board {i}",
            "chip_hint": "esp32-s3", "vendor_hint": "Acme", "brand": None, "page": f"https://acme.example/{i}",
            "registry_url": f"{PIO}board_{i}.json"}


STATE = {"generated": "2026-09-07", "registry": REGISTRY, "leads": [lead(i) for i in range(1, 6)]}


def prov(i, listed_on=DAY):
    return universe_leads.provenance(STATE, STATE["leads"][i - 1], listed_on)


def key(i, listed_on=DAY):
    return rw.universe_key(prov(i, listed_on))


def pair(tmp_path, queue=None):
    d = tmp_path / "docs" / "demand"
    d.mkdir(parents=True, exist_ok=True)
    (d / "research-queue.json").write_text(json.dumps(queue or {"version": 1, "reopen_after_days": 30,
                                                                 "candidates": {}}))
    return d


def run_pass(d, *, today=DAY, gh=None, universe=STATE, close=True):
    writes: dict = {}
    outs = broker.universe_pass(d, SNAP, gh=gh or gh_remote(), today=today, repo_slug=SLUG, now=NOW,
                                writes=writes, universe=copy.deepcopy(universe) if universe else None, close=close)
    return outs, writes


def receipts(d):
    p = d / broker.RECEIPTS_NAME
    return json.loads(p.read_text())["receipts"] if p.exists() else []


def live(d):
    return [r for r in receipts(d) if r["state"] not in rw.TERMINAL_STATES]


# --- identity ------------------------------------------------------------------------------------------------

def test_the_class_the_key_the_kind_and_the_shapes_the_launcher_and_relay_read():
    assert rw.class_of(rw.SOURCE_UNIVERSE) == rw.CLASS_UNIVERSE and rw.CLASS_UNIVERSE in rw.CLASSES
    assert rw.default_verification_kind({"source": rw.SOURCE_UNIVERSE}) == rw.KIND_CATALOG_PART
    k = key(1)
    assert k.startswith("universe-") and len(k) == len("universe-") + 24 and rw.safe_key(k)
    assert key(1, "2026-12-13") != k                                  # a later lifecycle is a new key
    assert kinds.kind_of(rw.branch_for(k)) == "research"              # the demand canary's kind; no human-only change
    assert relay.work_class({"source": rw.SOURCE_UNIVERSE, "state": "reserved"}) == "board"
    ok, unsafe = work_record.launchable(json.dumps({"receipts": [{"key": k, "branch": rw.branch_for(k)}]}))
    assert ok == [(k, rw.branch_for(k))] and unsafe == []


def test_an_unreadable_provenance_is_refused():
    good = prov(1)
    assert rw.readable_universe_provenance(good)
    for bad in ({**good, "extra": 1}, {**good, "listed_on": "20261212"},
                {**good, "lead": {**good["lead"], "page": "not a url"}},
                {**good, "lead": {**good["lead"], "entries": ["pioarduino:zzz"]}},
                {**good, "lead": {**good["lead"], "source_key": "arduino-esp32:board_1",
                                  "entries": ["arduino-esp32:board_1"]}},
                {**good, "lead": {**good["lead"], "name_hint": "x" * 161}},
                {**good, "registry": {**good["registry"], "fetched": None}}):
        assert not rw.readable_universe_provenance(bad), bad


# --- the pass: no daily cap, three live at most ----------------------------------------------------------------

def test_one_pass_starts_three_items_in_lead_order_then_stops_at_the_live_cap(tmp_path):
    d = pair(tmp_path)
    outs, writes = run_pass(d)
    started = [o.key for o in outs if o.action == rw.START and o.receipts_changed]
    assert started == [key(1), key(2), key(3)]                        # no daily cap; the lead order decides
    rows = receipts(d)
    assert [r["key"] for r in rows] == started and all(rw._readable_receipt(r) for r in rows)
    r = rows[0]
    assert r["source"] == rw.SOURCE_UNIVERSE and r["term"] == "Acme Board 1" and r["phase"] == rw.PHASE_RESEARCH
    assert r["universe"] == prov(1) and r["candidate"]["universe"] == prov(1) and r["started_on"] == DAY
    assert "window" not in r and "metrics" not in r and r["branch"] == rw.branch_for(key(1))
    assert outs[-1].action == rw.DEFER and "live cap of 3 universe" in outs[-1].reason
    assert writes["work-receipts.json"] == (d / broker.RECEIPTS_NAME).read_bytes()
    again, _ = run_pass(d)                                            # the same day: nothing new, nothing lost
    assert not any(o.action == rw.START for o in again) and len(receipts(d)) == 3


def test_live_items_never_hold_the_class_and_a_settled_board_is_not_restarted(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    nxt = "2026-12-13"
    outs, _ = run_pass(d, today=nxt)                                  # three RESUMEs, each skipped, then the cap
    assert {o.key for o in outs if o.action == rw.RESUME} == {key(1), key(2), key(3)}
    assert len(receipts(d)) == 3
    work_record.settle(d, key(2), state="abandoned", reason="no live primary source: fixture", today=nxt)
    outs, _ = run_pass(d, today=nxt)
    started = [o.key for o in outs if o.action == rw.START and o.receipts_changed]
    assert started == [key(4, nxt)]                                   # board 2 is held, board 4 takes the slot
    assert len(live(d)) == 3


def test_exhausted_universe_work_with_no_remote_trace_is_settled_abandoned_and_held(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    later = "2026-12-14"                                              # two UTC days: the research window is over
    outs, _ = run_pass(d, today=later)
    by_key = {r["key"]: r for r in receipts(d)}
    for i in (1, 2, 3):
        r = by_key[key(i)]
        assert r["state"] == "abandoned", i
        assert r["resolution"]["reason"] == f"research window over: no PR in 2 UTC days (started {DAY})"
    queue = json.loads((d / "research-queue.json").read_text())["candidates"]
    assert queue[key(1)]["status"] == rw.STATUS_CLOSED
    started = [o.key for o in outs if o.action == rw.START and o.receipts_changed]
    assert started == [key(4, later), key(5, later)]                  # 1-3 held for the reopen window


def test_a_receipt_with_a_remote_branch_is_never_abandoned(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    gh = gh_remote(refs=json.dumps([{"ref": f"refs/heads/{rw.branch_for(key(1))}"}]))
    run_pass(d, today="2026-12-14", gh=gh)
    assert {r["key"]: r["state"] for r in receipts(d)}[key(1)] == "reserved"


def test_after_an_earlier_pass_closed_an_item_the_pass_settles_and_closes_nothing(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    before = (d / broker.RECEIPTS_NAME).read_bytes()
    outs, writes = run_pass(d, today="2026-12-14", close=False)
    assert not any(o.closed for o in outs) and not writes
    assert (d / broker.RECEIPTS_NAME).read_bytes() == before


def test_without_a_lead_state_the_pass_still_recovers_live_work_and_starts_nothing(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    outs, _ = run_pass(d, today="2026-12-13", universe=None)
    assert {o.key for o in outs if o.action == rw.RESUME} == {key(1), key(2), key(3)}
    assert len(receipts(d)) == 3


def test_a_live_universe_receipt_is_no_orphan_for_the_other_classes(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    for cls in (rw.CLASS_SEARCH, rw.CLASS_PAM, rw.CLASS_HYGIENE, rw.CLASS_RESOLVER):
        out = broker.reserve(d, SNAP, gh=gh_remote(), today="2026-12-13", repo_slug=SLUG, new_pam=False,
                             source_class=cls, close=False)
        assert out.action != rw.DEFER or "matches no open candidate" not in out.reason, (cls, out.reason)


# --- intake: never twice -------------------------------------------------------------------------------------

def closed(i, status, closed_on, listed_on="2026-10-01"):
    p = prov(i, listed_on)
    outcome = ({"status": status, "reason": "fixture"} if status != "delivered"
               else {"pr_url": "https://github.com/o/r/pull/1", "verification_kind": rw.KIND_CATALOG_PART})
    return rw.universe_key(p), {"term": p["lead"]["name_hint"], "source": rw.SOURCE_UNIVERSE, "status": rw.STATUS_CLOSED,
                                "first_seen": listed_on, "history": [], "linked_work": [], "universe": p,
                                "outcome": outcome, "closed_on": closed_on}


def view_keys(queue, **kw):
    view = broker.intake(queue, SNAP, receipts=kw.pop("receipts", []), universe_state=STATE, today=DAY, **kw)
    return [k for k, c in view["candidates"].items()
            if c.get("source") == rw.SOURCE_UNIVERSE and c.get("status") != rw.STATUS_CLOSED]


def test_intake_joins_at_most_the_live_cap_of_new_leads_in_order():
    assert view_keys({"version": 1, "candidates": {}}) == [key(1), key(2), key(3)]


def test_an_abandoned_or_rejected_board_waits_out_the_reopen_window_and_a_delivered_one_never_returns():
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed(1, "abandoned", "2026-11-20"),
                                                                     closed(2, "rejected", "2026-11-11"),
                                                                     closed(3, "delivered", "2025-01-01")])}
    got = view_keys(q)
    assert key(1) not in got and key(3) not in got                    # 22 days ago; delivered at any age
    assert got == [key(2), key(4), key(5)]                            # 31 days ago: a new lifecycle, a new key
    q["candidates"]["broken"] = {**closed(4, "abandoned", "not-a-date")[1]}
    assert key(4) not in view_keys(q)                                 # an unreadable date holds


def test_an_open_candidate_holds_every_entry_of_its_board_and_another_source_owns_its_term():
    _k, c = closed(1, "abandoned", DAY)
    c.update(status=rw.STATUS_NEW, outcome=None, closed_on=None, term="Acme Board Zero")
    c["universe"]["lead"].update(entries=["pioarduino:board_0", "pioarduino:board_2"], name_hint="Acme Board Zero",
                                 source_key="pioarduino:board_0")
    open_key = rw.universe_key(c["universe"])
    q = {"version": 1, "candidates": {open_key: c,
                                      "acme board 3": {"term": "Acme Board 3", "source": "gsc_query",
                                                       "status": rw.STATUS_CLOSED}}}
    got = view_keys(q)
    assert got == [open_key, key(1), key(4), key(5)]                 # board 2 is open work, board 3 a search term
    c2 = copy.deepcopy(c)
    c2["universe"]["lead"].update(entries=["pioarduino:board_9"], source_key="pioarduino:board_9",
                                  name_hint="Acme Board 1")
    c2["term"] = "Acme Board 1"
    q["candidates"][rw.universe_key(c2["universe"])] = c2
    assert key(1) not in view_keys(q)                                 # an open universe item owns its term too


# --- the executor's write path and the closure -----------------------------------------------------------------

def test_work_record_adopts_validates_and_settles_a_universe_item(tmp_path):
    d = pair(tmp_path)
    run_pass(d)
    cand = work_record.adopt(d, key(1), today=DAY)
    assert cand["universe"] == prov(1)
    v = work_record.validate(d, key(1), {"validated_by": "fixture", "primary_sources": ["https://acme.example/1"],
                                         "expected_ids": ["acme-board-1"]}, today=DAY)
    assert v["validation"]["verification_kind"] == rw.KIND_CATALOG_PART
    assert work_record.check(d, today=DAY)["problems"] == []


def test_a_delivered_universe_item_carries_its_registry_provenance_as_evidence():
    p = prov(1)
    k = rw.universe_key(p)
    url = "https://github.com/fcavalcantirj/esp-atlas/pull/3001"
    candidate = {"term": "Acme Board 1", "source": rw.SOURCE_UNIVERSE, "status": rw.STATUS_LINKED,
                 "first_seen": DAY, "history": [], "linked_work": [url], "universe": p,
                 "validation": {"identity_verified": True, "term_key": rw.term_key("Acme Board 1"),
                                "validated_by": "fixture", "verified_on": DAY,
                                "primary_sources": ["https://acme.example/1"], "expected_ids": ["acme-board-1"],
                                "forbidden_ids": [], "verification_kind": rw.KIND_CATALOG_PART}}
    pr = {"url": url, "merged": True, "merge_sha": "a" * 40, "merged_at": "2026-12-12T10:00:00Z"}
    observed = {"kind": rw.KIND_CATALOG_PART, "query": "Acme Board 1", "merge_sha": "a" * 40, "contains_merge": True,
                "checked_at": "2026-12-12T11:00:00+00:00", "http": 200, "deployment": "dpl_1",
                "ids": ["acme-board-1"], "missing": [], "forbidden_hits": []}
    receipt = {"key": k, "branch": rw.branch_for(k), "term": "Acme Board 1", "phase": rw.PHASE_AUTHOR,
               "state": "reserved", "started_on": DAY, "source": rw.SOURCE_UNIVERSE, "universe": p,
               "linked_work": [url], "pr_url": url}
    res = rw.verify_resolution(candidate, pr, observed, DAY, work_receipts=[receipt])
    assert res.status == "delivered" and res.evidence["universe"] == p and res.evidence["source"] == rw.SOURCE_UNIVERSE


# --- the demand job -------------------------------------------------------------------------------------------

def test_the_demand_job_runs_the_universe_pass_with_the_worktrees_leads(monkeypatch, tmp_path):
    seen = {}

    def fake(demand_dir, snap, **kw):
        seen.update(kw, dir=demand_dir)
        return [broker.Outcome(rw.NOOP, "nothing", "")]
    monkeypatch.setattr(broker, "universe_pass", fake)
    d = demand_run.Decision({"date": DAY, "items": []}, False, "x")
    d.base = {"research-queue.json": None, "work-receipts.json": None}
    line = demand_run._universe_work(tmp_path, d, gh_remote(), NOW, SLUG, universe=STATE, close=False)
    assert seen["dir"] == tmp_path / "docs/demand" and seen["universe"] == STATE and seen["close"] is False
    assert "nothing" in line


def test_main_wires_the_worktree_lead_reader(monkeypatch):
    seen = {}

    def fake_run(**kw):
        seen.update(kw)
        return demand_run.RunResult(date=DAY, reason="fixture")
    monkeypatch.setattr(demand_run, "run", fake_run)
    demand_run.main([])
    assert seen["universe_reader"] is universe_leads.read
