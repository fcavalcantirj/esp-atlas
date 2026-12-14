"""SPEC-jr-self-heal.md §1b — a lane that produced nothing over the stall window is an incident for the heal
delegate, in the same store as a red CI check; a lane producing again resolves it. No GitHub, no network."""
from __future__ import annotations

import ci_watch as cw

NOW = "2026-11-18T23:02:00+00:00"
LATER = "2026-11-19T06:02:00+00:00"
Y = {"backfill": {"ticks": 24, "units": 72, "produced": 0}, "firmware": {"ticks": 24, "units": 72, "produced": 0},
     "topics": {"ticks": 24, "units": 48, "produced": 0}, "window_ticks": 24, "ticks_in_window": 24}
STALL = {"lanes": ["firmware", "topics"], "stall_ticks": 24, "yields": Y}
STAGES = [{"name": "backfill", "summary": "backfilled 0, skipped 0, cooling 84", "counts": {"filled": 0, "skipped": 0, "cooled": 0, "cooling": 84}},
          {"name": "admit", "summary": "admitted 0 (already_catalogued 90)", "counts": {"admitted": 0}},
          {"name": "admit_topics", "summary": "topics=v1:unexpected-maker,waveshare fetched=102 prefiltered=10 scored_clean=0 authored=0", "counts": {}}]
REJECTS = {"already_catalogued": 90, "skipped_scoring": 10}


def test_one_incident_per_stalled_lane_with_the_ticks_evidence(tmp_path):
    store = cw.Store(tmp_path / "incidents.json")
    out = cw.stall_watch(store, STALL, Y, NOW, stages=STAGES, rejects=REJECTS)
    assert out["status"] == "ok" and len(out["incidents"]) == 2 and out["resolved"] == []
    recs = store._load()["incidents"]
    fw = next(r for r in recs.values() if r["context"]["check"] == "stall:firmware")
    assert fw["state"] == "open" and fw["branch"].startswith("jr/heal-") and fw["fingerprint"] == cw.stall_fingerprint("firmware")
    ev = fw["context"]["evidence"]
    assert ev["stage_summaries"] == {"admit": "admitted 0 (already_catalogued 90)"} and ev["stage_counts"]["admit"]["admitted"] == 0
    assert ev["yield"] == Y["firmware"] and ev["tick_rejects"] == REJECTS and fw["context"]["kind_detail"] == "stall"
    assert any("stall" in n.lower() or "produced nothing" in n for n in out["nudges"])


def test_the_same_stalled_lane_next_tick_is_not_a_second_incident(tmp_path):
    store = cw.Store(tmp_path / "incidents.json")
    cw.stall_watch(store, STALL, Y, NOW, stages=STAGES)
    out = cw.stall_watch(store, STALL, Y, LATER, stages=STAGES)
    assert out["incidents"] == ["stall:firmware already open", "stall:topics already open"]
    assert len(store._load()["incidents"]) == 2


def test_a_lane_producing_again_resolves_its_incident_and_a_recurrence_gets_a_suffix(tmp_path):
    store = cw.Store(tmp_path / "incidents.json")
    cw.stall_watch(store, STALL, Y, NOW, stages=STAGES)
    y2 = {**Y, "firmware": {"ticks": 24, "units": 72, "produced": 2}}
    out = cw.stall_watch(store, {**STALL, "lanes": ["topics"]}, y2, LATER)
    recs = store._load()["incidents"]
    fw_id = next(r["id"] for r in recs.values() if r["context"]["check"] == "stall:firmware")
    assert out["resolved"] == [fw_id] and recs[fw_id]["state"] == "resolved"
    assert any(n.startswith("✅ Jr stall") and "firmware produced again" in n for n in out["nudges"])
    again = cw.stall_watch(store, STALL, Y, "2026-11-21T00:02:00+00:00")
    assert any(i.endswith("-2") for i in again["incidents"])


def test_the_launcher_claims_a_stall_incident_like_a_ci_one(tmp_path):
    store = cw.Store(tmp_path / "incidents.json")
    cw.stall_watch(store, {**STALL, "lanes": ["firmware"]}, Y, NOW, stages=STAGES)
    rec = store.claim(LATER)
    assert rec is not None and rec["state"] == "dispatched" and rec["context"]["check"] == "stall:firmware"
    assert rec["context"]["failed"] == "firmware produced nothing over 24 ticks"


def test_a_lane_with_its_own_stall_window_says_that_window(tmp_path):
    """jr/yield_ledger.stall gives stall_ticks and ticks_in_window per lane (topics: topics_stall_ticks 48)."""
    store = cw.Store(tmp_path / "incidents.json")
    topics = {"ticks": 48, "units": 96, "produced": 0}
    stall = {"lanes": ["topics"], "stall_ticks": {"topics": 48}, "yields": {"topics": topics, "ticks_in_window": {"topics": 48}}}
    cw.stall_watch(store, stall, Y, NOW, stages=STAGES)
    rec = store.claim(LATER)
    assert rec["context"]["failed"] == "topics produced nothing over 48 ticks"
    ev = rec["context"]["evidence"]
    assert ev["stall_ticks"] == 48 and ev["window"] == 48 and ev["yield"] == topics


def test_dry_run_records_nothing_and_no_stall_records_nothing(tmp_path):
    store = cw.Store(tmp_path / "incidents.json")
    out = cw.stall_watch(store, STALL, Y, NOW, dry_run=True)
    assert out["would"] == ["record stall incident stall:firmware", "record stall incident stall:topics"]
    assert not (tmp_path / "incidents.json").exists()
    out = cw.stall_watch(store, None, Y, NOW)
    assert out == {"status": "ok", "incidents": [], "resolved": [], "nudges": []}
    assert cw.stall_verdicts({"lanes": []}) == [] and cw.stall_verdicts("x") == []


def test_a_broken_store_is_unavailable_never_fatal(tmp_path):
    p = tmp_path / "incidents.json"
    p.write_text("{not json")
    out = cw.stall_watch(cw.Store(p), STALL, Y, NOW)
    assert out["status"] == "unavailable" and "unreadable incident store" in out["why"]


# --- a stalled backfill lane is the resolver class's work, never a heal incident (2026-12-13) ----------------------
# stall:backfill fired twice (-4 Dec 11, -5 Dec 13): 82 boards tried, none grounded, and each heal wrote "no code
# change" (#2767, BLOCKed). What would make the lane produce is a vendor x field extractor: the resolver demand class's
# work item (jr/research_work.py, from the gauge). One coding hand-off per gap, not two.

def test_a_stalled_backfill_lane_is_no_heal_incident_and_the_other_lanes_are_unchanged(tmp_path):
    assert cw.RESOLVER_HANDOFF_LANES == frozenset({"backfill"})
    stall = {"lanes": ["backfill", "firmware"], "stall_ticks": 24, "yields": Y}
    assert [v.check for v in cw.stall_verdicts(stall, STAGES, REJECTS)] == ["stall:firmware"]
    assert [v.check for v in cw.stall_verdicts({**stall, "lanes": ["topics", "backfill"]})] == ["stall:topics"]
    store = cw.Store(tmp_path / "incidents.json")
    out = cw.stall_watch(store, {**stall, "lanes": ["backfill"]}, Y, NOW, stages=STAGES)
    assert out["incidents"] == [] and store._load()["incidents"] == {} and store.claim(LATER) is None
    assert cw.stall_watch(store, {**stall, "lanes": ["backfill"]}, Y, NOW, dry_run=True)["would"] == []


def test_a_dry_run_with_backfill_and_another_stalled_lane_would_record_only_the_other_and_writes_nothing(tmp_path):
    """The tick's dry run (`stall_watch(..., dry_run=True)`) on an empty store: backfill beside a stalled lane would
    record that lane's incident only, and the store stays empty (no file written)."""
    store = cw.Store(tmp_path / "incidents.json")
    stall = {"lanes": ["backfill", "firmware"], "stall_ticks": 24, "yields": Y}
    out = cw.stall_watch(store, stall, Y, NOW, stages=STAGES, rejects=REJECTS, dry_run=True)
    assert out["would"] == ["record stall incident stall:firmware"], out
    assert not (tmp_path / "incidents.json").exists()


def test_the_hand_off_is_named_where_the_stall_verdicts_are_made():
    doc = cw.stall_verdicts.__doc__ or ""
    assert "RESOLVER_HANDOFF_LANES" in doc and "jr/research_work.py" in doc and "resolver" in doc


def test_a_live_backfill_stall_from_before_still_resolves_when_the_lane_produces(tmp_path):
    """214785f8dec6-5 (pr_opened, heal #2767) was recorded before this change: it is never stranded. It stays one
    live record while backfill is silent (no second incident, no dispatch) and resolves once backfill produces."""
    store = cw.Store(tmp_path / "incidents.json")
    old = cw.Verdict(kind="incident", source="yield", check="stall:backfill", fingerprint=cw.stall_fingerprint("backfill"),
                     failed="backfill produced nothing over 24 ticks", kind_detail="stall")
    rec = store.record(old, NOW)
    data = store._load()
    data["incidents"][rec["id"]].update(state="pr_opened", pr=2767)
    store._save(data)
    silent = cw.stall_watch(store, {"lanes": ["backfill"], "stall_ticks": 24, "yields": Y}, Y, LATER, stages=STAGES)
    assert silent["incidents"] == [] and silent["resolved"] == [] and len(store._load()["incidents"]) == 1
    assert store._load()["incidents"][rec["id"]]["state"] == "pr_opened"
    produced = {**Y, "backfill": {"ticks": 24, "units": 72, "produced": 1}}
    out = cw.stall_watch(store, {"lanes": []}, produced, "2026-11-19T07:02:00+00:00")
    assert out["resolved"] == [rec["id"]] and store._load()["incidents"][rec["id"]]["state"] == "resolved"
