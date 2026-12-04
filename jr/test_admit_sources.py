"""The admit lane's second candidate source: GitHub repos that ship an esp-web-tools manifest
(SPEC-espatlas-jr.md §3b, "The esp-web-tools manifest source"). Same lane, same guards, same memory;
only the candidate list grows. The query list and the per-tick cap are committed in
jr/admit_sources.json; every candidate from this source prints its source."""
from __future__ import annotations

import json
import urllib.parse
from datetime import datetime, timedelta, timezone

import admit_sources
import memory
import stage_admit
import tools
from test_stage_admit import NOW, _ctx, _entry, _meta, _reply, root  # noqa: F401 — `root` is a fixture
from budget import Budget
import tick
import pytest

pytestmark = pytest.mark.usefixtures("esp_sketch_raw")

CFG = {"ewt_manifest": {"queries": [{"id": "manifest-json", "q": '"chipFamily" "parts" filename:manifest.json'},
                                    {"id": "install-button", "q": "esp-web-install-button extension:html"}],
                        "search_calls_per_tick": 1, "per_page": 100, "max_pages": 10}}


def _hit(full_name, rid):
    return {"repository": {"full_name": full_name, "id": rid, "fork": False}}


def _search_ctx(root, hits, metas=None, budget=None, fail=None, dry_run=False):
    """A ctx whose `gh` answers search/code with `hits` (or `fail` as a failed call) and repos/* from `metas`.
    Every search path it was asked for is kept in ctx.searches."""
    metas = metas or {}
    budget = budget or Budget(clock=lambda: 0.0)
    searches = []

    def gh(*a):
        path = a[1]
        if path.startswith("search/code"):
            searches.append(path)
            if fail:
                return _reply({"__status__": fail}, path)
            return _reply({"total_count": len(hits), "incomplete_results": False, "items": hits}, path)
        return _reply(metas.get(path), path)

    ctx = tick.TickContext(root=root, ledger_path=root / "jr" / "proposed_ledger.json", now=NOW,
                           gh=budget.wrap(gh), git=lambda *a: None, budget=budget, dry_run=dry_run, env={})
    ctx.searches = searches
    return ctx


@pytest.fixture
def cfg(monkeypatch):
    monkeypatch.setattr(admit_sources, "load", lambda path=None: CFG)
    return CFG


def test_the_query_list_and_the_cap_are_committed():
    cfg = admit_sources.load()
    src = cfg["ewt_manifest"]
    assert src["queries"] and all(q["id"] and q["q"] for q in src["queries"])
    assert len({q["id"] for q in src["queries"]}) == len(src["queries"])
    assert src["search_calls_per_tick"] == 1 and 1 <= src["max_pages"] <= 10 and src["per_page"] == 100


def test_the_search_slot_rotates_by_utc_hour_through_every_query_and_page(cfg):
    seen = {admit_sources.slot(NOW + timedelta(hours=h), cfg["ewt_manifest"]) for h in range(20)}
    assert seen == {(q["id"], p) for q in cfg["ewt_manifest"]["queries"] for p in range(1, 11)}
    assert admit_sources.slot(NOW, cfg["ewt_manifest"]) == admit_sources.slot(NOW, cfg["ewt_manifest"])


def test_a_manifest_repo_enters_the_admit_lane_and_is_admitted_with_its_source(root, monkeypatch, cfg):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    metas = {"repos/n/newtool": _meta("n/newtool", stars=30, description="A Cardputer tool", rid=13)}
    ctx = _search_ctx(root, [_hit("n/newtool", 13)], metas=metas)
    res = stage_admit.run(ctx, budget=3)
    qid, page = admit_sources.slot(NOW, CFG["ewt_manifest"])
    assert res.admitted == 1 and res.paths == ["data/firmware/newtool/firmware.md", "data/recipes/m5cardputer__newtool"]
    assert f"newtool: +record (source: ewt-manifest:{qid})" in res.summary
    assert memory.load(root / "jr" / "proposed_ledger.json")["by_id"]["newtool"]["repo_id"] == 13
    q = next(x["q"] for x in CFG["ewt_manifest"]["queries"] if x["id"] == qid)
    assert ctx.searches == [f"search/code?q={urllib.parse.quote(q)}&per_page=100&page={page}"]


def test_one_counted_search_call_per_tick_whatever_the_hits(root, monkeypatch, cfg):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    budget = Budget(clock=lambda: 0.0)
    ctx = _search_ctx(root, [], budget=budget)
    stage_admit.run(ctx, budget=3)
    assert len(ctx.searches) == 1 and budget.calls == 3     # the launcher catalog + the submissions list + the search


def test_a_repo_in_both_sources_is_one_candidate_and_one_paid_fetch(root, monkeypatch, cfg):
    monkeypatch.setattr(tools, "fetch_launcher_catalog",
                        lambda: [_entry("My Cardputer Tool", "https://github.com/n/newtool")])
    metas = {"repos/n/newtool": _meta("n/newtool", stars=30, description="A Cardputer tool", rid=13)}
    ctx = _search_ctx(root, [_hit("N/NewTool", 13)], metas=metas)
    res = stage_admit.run(ctx, budget=3)
    assert len(ctx.searches) == 1 and res.admitted == 1 and "same_repo_this_tick" not in res.rejects
    assert "source: ewt-manifest" not in res.summary        # the launcher entry is the group's representative


def test_a_decided_manifest_repo_is_skipped_without_a_call(root, monkeypatch, cfg):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    memory.record_rejected("oldtool", "o/oldtool", "below_floor: 3 stars / 0 forks", ttl_days=30, repo_id=77,
                           path=root / "jr" / "proposed_ledger.json", now=NOW)
    budget = Budget(clock=lambda: 0.0)
    ctx = _search_ctx(root, [_hit("o/oldtool", 77)], budget=budget)
    res = stage_admit.run(ctx, budget=3)
    assert len(ctx.searches) == 1 and res.admitted == 0 and budget.calls == 3 and "backlog 0 undecided" in res.summary


def test_a_failed_search_is_named_and_the_launcher_lane_still_runs(root, monkeypatch, cfg):
    monkeypatch.setattr(tools, "fetch_launcher_catalog",
                        lambda: [_entry("My Cardputer Tool", "https://github.com/n/newtool")])
    metas = {"repos/n/newtool": _meta("n/newtool", stars=30, description="A Cardputer tool", rid=13)}
    res = stage_admit.run(_search_ctx(root, [], metas=metas, fail="HTTP 403: rate limit"), budget=3)
    assert res.admitted == 1 and not res.needs_human
    assert "ewt-manifest: search failed (HTTP 403: rate limit)" in res.summary


def test_the_backlog_line_counts_each_source_and_skips_aggregate_per_source(root, monkeypatch, cfg):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    metas = {"repos/a/lowone": _meta("a/lowone", stars=2, forks=0, rid=5),
             "repos/b/lowtwo": _meta("b/lowtwo", stars=1, forks=0, rid=6)}
    res = stage_admit.run(_search_ctx(root, [_hit("a/lowone", 5), _hit("b/lowtwo", 6)], metas=metas), budget=3)
    assert "backlog 2 undecided" in res.summary and "by source: ewt-manifest 2" in res.summary
    assert "skipped 2 ewt-manifest repos: below_floor 2" in res.summary
    assert "launcher repos" not in res.summary


def test_the_kill_switch_turns_the_source_off_without_a_call(root, monkeypatch, cfg):
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda: [])
    ctx = _search_ctx(root, [_hit("n/newtool", 13)])
    ctx.env = {"JR_ADMIT_EWT": "0"}
    res = stage_admit.run(ctx, budget=3)
    assert ctx.searches == [] and res.admitted == 0 and "ewt-manifest: off (JR_ADMIT_EWT=0)" in res.summary
