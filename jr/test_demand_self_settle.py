"""Every class settles its own exhausted work (SPEC-demand-work-consumer.md, "Every class settles its own exhausted
work", 2026-12-12). Before it, an exhausted search, PAM or hygiene receipt stayed live until a person ran
`work_record.py settle` or `retry`; only the resolver, universe and dead-source passes settled theirs.

One search (GSC), one PAM and one hygiene item are reserved on 2026-12-10 through the broker itself; on 2026-12-12 their
research window is over and the daily run (demand_run.run, git/gh fakes, nothing reaches the network) must settle all
three `abandoned` in that one run, each in its own class's pass, then let each class plan its next item, hold the closed
term / lead / record for the reopen window, never settle work with a remote trace, and leave the resolver, universe and
dead-source passes' `close` exactly as before."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import demand_broker as broker
import demand_run
import pam_leads as pam
import pam_run
import quote_run
import research_queue
import research_work as rw
import work_record
from test_demand_broker import REAL_SNAPSHOT as _REAL_SNAPSHOT, SLUG, gh_remote, qualifying, staged
from test_demand_run import Proc, git_ok
from test_pam_leads import NOW as PAM_NOW, Fetch

D0, D1, D2, D3 = "2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"
NOW2 = datetime(2026, 12, 12, 11, 15, tzinfo=timezone.utc)
CATALOG = [{"id": "board-c", "name": "ES3C28P"}]       # the PAM fixture's one potential gap is ES3N28P
ROW = {"record": "data/boards/m5stack/m5dial/board.md", "id": "m5dial",
       "quotes": ["PORT.A | G13 | G15"], "urls": ["https://docs.m5stack.com/en/core/M5Dial"]}
ROW2 = {"record": "data/boards/seeed/xiao-esp32c5/board.md", "id": "xiao-esp32c5",
        "quotes": ["you can draw NmA"], "urls": ["https://wiki.seeedstudio.com/xiao_esp32c5_getting_started/"]}
GSC_KEY = rw.work_key("fnk0104s", "2026-11-03")       # the real snapshot's first UNRESOLVED row (first_seen)
REAL_SNAPSHOT = qualifying(_REAL_SNAPSHOT)   # keeloq_mfcodes stays a qualifying search item here
KEELOQ_KEY = rw.work_key("keeloq_mfcodes", "2026-11-03")
WINDOW_OVER = f"research window over: no PR in 2 UTC days (started {D0})"
QUEUE_PATH, RECEIPTS_PATH = "docs/demand/research-queue.json", "docs/demand/work-receipts.json"


def snap(date, *, keeloq=True):
    items = [it for it in REAL_SNAPSHOT["items"] if keeloq or it["term"] != "keeloq_mfcodes"]
    return {**copy.deepcopy(REAL_SNAPSHOT), "date": date, "items": copy.deepcopy(items)}


def quote_report(*rows, date):
    return {"version": 1, "date": date, "complete": True, "records": [copy.deepcopy(r) for r in rows],
            "counts": {"fail": len(rows), "with_quotes": 300}}


def quote_key(row, date=D0):
    return rw.quote_key({**row, "report_date": date})


PAM_STATE = pam.refresh(None, CATALOG, now=PAM_NOW, fetch=Fetch())
PAM_KEY = pam.candidate_leads(PAM_STATE)[0]["key"]


def seed(root: Path, *, keeloq=True) -> Path:
    """On D0 the broker reserves one item of each class: fnk0104s (search), ES3N28P (PAM), m5dial (hygiene)."""
    d = root / "docs" / "demand"
    d.mkdir(parents=True)
    (d / "research-queue.json").write_text(json.dumps({"version": 1, "reopen_after_days": 30, "candidates": {}}))
    (d / "pam-leads.json").write_text(json.dumps(PAM_STATE))
    (d / broker.QUOTE_REPORT_NAME).write_text(json.dumps(quote_report(ROW, ROW2, date=D0)))
    for cls, kw in ((rw.CLASS_SEARCH, {}), (rw.CLASS_PAM, {"new_pam": True}), (rw.CLASS_HYGIENE, {"new_quote": True})):
        kw.setdefault("new_pam", False)
        out = broker.reserve(d, snap(D0, keeloq=keeloq), gh=gh_remote(), today=D0, repo_slug=SLUG, source_class=cls,
                             **kw)
        assert out.action == rw.START, (cls, out.line())
    assert [r["key"] for r in receipts(d)] == [GSC_KEY, PAM_KEY, quote_key(ROW)]
    return d


def receipts(d):
    p = d / broker.RECEIPTS_NAME
    return json.loads(p.read_text())["receipts"] if p.exists() else []


def states(d):
    return {r["key"]: r["state"] for r in receipts(d)}


def queue(d):
    return json.loads((d / "research-queue.json").read_text())["candidates"]


def miner(date, *, keeloq=True):
    """The day's snapshot, as the live miner writes it; the committed queue is left as it is."""
    def mine(wt_path: Path, *, python: str, telegram: bool):
        d = wt_path / "docs" / "demand"
        (d / f"{date}.json").write_text(json.dumps(snap(date, keeloq=keeloq), indent=1), encoding="utf-8")
        (d / "unresolved.json").write_text("{}", encoding="utf-8")
        return Proc(returncode=0)
    return mine


def pam_unchanged(wt_path, *, now):
    return pam_run.RefreshResult("unchanged", leads=2, potential_gaps=1)


def quotes_on(*rows):
    def refresh(wt_path, *, now):
        doc = quote_report(*rows, date=now.date().isoformat())
        (wt_path / quote_run.STATE_PATH).write_text(json.dumps(doc))
        return quote_run.RefreshResult("updated", changed_paths=(quote_run.STATE_PATH,), counts=doc["counts"],
                                       complete=True)
    return refresh


def run(root, *, now=NOW2, gh=None, git=None, keeloq=True, quotes=(ROW, ROW2)):
    return demand_run.run(now=now, root=root, repo_slug=SLUG, python="/venv/bin/python", git=git or git_ok(),
                          gh=gh or gh_remote(), miner=miner(now.date().isoformat(), keeloq=keeloq),
                          pam_refresh=pam_unchanged, quote_refresh=quotes_on(*quotes))


# --- one daily run settles all three ---------------------------------------------------------------------------

def test_one_daily_run_settles_the_exhausted_search_pam_and_hygiene_receipts_abandoned(tmp_path):
    d, git = seed(tmp_path), git_ok()
    res = run(tmp_path, git=git)
    assert not res.aborted and res.published, res.line()
    rows = {r["key"]: r for r in receipts(d)}
    for key in (GSC_KEY, PAM_KEY, quote_key(ROW)):
        assert rows[key]["state"] == "abandoned", key
        assert rows[key]["resolution"]["reason"] == WINDOW_OVER
        assert rows[key]["resolution"]["evidence"] == {"settled_by": work_record.SETTLED_BY}
        assert f"closed {key} (abandoned)" in res.work
    q = queue(d)
    assert q["fnk0104s"]["status"] == q[PAM_KEY]["status"] == q[quote_key(ROW)]["status"] == rw.STATUS_CLOSED
    assert all(q[k]["outcome"] == {"status": "abandoned", "reason": WINDOW_OVER}
               for k in ("fnk0104s", PAM_KEY, quote_key(ROW)))
    assert QUEUE_PATH in staged(git) and RECEIPTS_PATH in staged(git)
    assert work_record.check(d, today=D2)["problems"] == []


def test_each_class_then_plans_its_next_item_in_the_same_run(tmp_path):
    d = seed(tmp_path)
    run(tmp_path)
    new = [(r["key"], r["source"]) for r in receipts(d) if r["started_on"] == D2]
    # search starts the next GSC term, hygiene the next record (m5dial is held), PAM has no other lead
    assert new == [(KEELOQ_KEY, "gsc_query"), (quote_key(ROW2, D2), rw.SOURCE_QUOTE)]


def test_abandon_exhausted_selects_by_class(tmp_path):
    d = seed(tmp_path)
    for cls, key in ((rw.CLASS_PAM, PAM_KEY), (rw.CLASS_HYGIENE, quote_key(ROW)), (rw.CLASS_SEARCH, GSC_KEY)):
        before = states(d)
        outs = broker.abandon_exhausted(d, gh=gh_remote(), today=D2, repo_slug=SLUG, writes={}, expected=None,
                                        source_class=cls)
        assert [o.closed for o in outs] == [key]
        after = states(d)
        assert {k for k in after if after[k] != before[k]} == {key}
    assert work_record.check(d, today=D2)["problems"] == []


def test_a_window_not_yet_over_settles_nothing(tmp_path):
    d = seed(tmp_path)
    run(tmp_path, now=datetime(2026, 12, 11, 11, 15, tzinfo=timezone.utc))
    assert {states(d)[k] for k in (GSC_KEY, PAM_KEY, quote_key(ROW))} == {"reserved"}


# --- a remote trace or an uncertain listing settles nothing ------------------------------------------------------

def gh_with(branch_prs=None, refs=(), refs_rc=0):
    """gh_remote, but `pr list --head <branch>` answers `branch_prs[branch]` and matching-refs lists `refs`."""
    base = gh_remote(refs=json.dumps([{"ref": f"refs/heads/{b}"} for b in refs]), refs_rc=refs_rc)
    branch_prs = branch_prs or {}

    def gh(*args):
        if args[:3] == ("pr", "list", "--head") and args[3] in branch_prs:
            base.calls.append(args)
            return Proc(returncode=0, stdout=json.dumps(branch_prs[args[3]]))
        return base(*args)

    gh.calls = base.calls
    return gh


def test_an_open_pr_or_a_remote_branch_is_never_abandoned(tmp_path):
    d = seed(tmp_path)
    gsc_branch, quote_branch = rw.branch_for(GSC_KEY), rw.branch_for(quote_key(ROW))
    pr = [{"number": 3200, "url": "https://github.com/fcavalcantirj/esp-atlas/pull/3200", "state": "OPEN",
           "headRefName": gsc_branch}]
    res = run(tmp_path, gh=gh_with({gsc_branch: pr}, refs=(gsc_branch, quote_branch)))
    assert states(d)[GSC_KEY] == "reserved" and states(d)[quote_key(ROW)] == "reserved"
    assert states(d)[PAM_KEY] == "abandoned"                           # its own branch holds nothing
    assert f"exhausted, but {gsc_branch} has remote work: not settled" in res.work
    assert f"exhausted, but {quote_branch} has remote work: not settled" in res.work


def test_an_incomplete_remote_listing_settles_nothing(tmp_path):
    d = seed(tmp_path)
    res = run(tmp_path, gh=gh_with(refs_rc=1))
    assert set(states(d).values()) == {"reserved"}
    assert "exhausted search work not settled" in res.work


# --- the holds: no new start inside the reopen window ---------------------------------------------------------

def test_a_settled_gsc_term_and_pam_lead_are_not_reserved_again(tmp_path):
    d = seed(tmp_path, keeloq=False)                                   # fnk0104s is the snapshot's only open term
    run(tmp_path, keeloq=False)
    assert states(d)[GSC_KEY] == "abandoned" and states(d)[PAM_KEY] == "abandoned"
    for day in (D2, D3, "2026-12-30"):
        for cls, kw in ((rw.CLASS_SEARCH, {}), (rw.CLASS_PAM, {"new_pam": True})):
            kw.setdefault("new_pam", False)
            out = broker.reserve(d, snap(day, keeloq=False), gh=gh_remote(), today=day, repo_slug=SLUG,
                                 source_class=cls, **kw)
            assert out.action == rw.NOOP, (day, cls, out.line())
            assert "exhausted" not in out.reason
    assert len(receipts(d)) == 4                                       # + m5dial's successor, xiao-esp32c5


def test_a_settled_hygiene_record_is_held_for_the_reopen_window_then_is_a_new_key(tmp_path):
    d = seed(tmp_path)
    run(tmp_path, quotes=(ROW,))                                       # the report lists only m5dial again
    assert states(d)[quote_key(ROW)] == "abandoned"
    assert not [r for r in receipts(d) if r["source"] == rw.SOURCE_QUOTE and r["started_on"] == D2]
    held = "2027-01-10"                                                # 29 days after closed_on
    (d / broker.QUOTE_REPORT_NAME).write_text(json.dumps(quote_report(ROW, date=held)))
    out = broker.reserve(d, snap(held), gh=gh_remote(), today=held, repo_slug=SLUG, new_pam=False,
                         source_class=rw.CLASS_HYGIENE, new_quote=True)
    assert out.action == rw.NOOP, out.line()
    after = "2027-01-11"                                               # 30 days: a new lifecycle, a new key
    (d / broker.QUOTE_REPORT_NAME).write_text(json.dumps(quote_report(ROW, date=after)))
    out = broker.reserve(d, snap(after), gh=gh_remote(), today=after, repo_slug=SLUG, new_pam=False,
                         source_class=rw.CLASS_HYGIENE, new_quote=True)
    assert out.action == rw.START and out.key == quote_key(ROW, after)


def closed_quote(row, status, closed_on, date="2026-10-01"):
    p = {**copy.deepcopy(row), "report_date": date}
    outcome = ({"status": status, "reason": "fixture"} if status != "delivered"
               else {"pr_url": "https://github.com/o/r/pull/1", "verification_kind": rw.KIND_CATALOG_QUOTE})
    return rw.quote_key(p), {"term": rw.quote_term(p), "source": rw.SOURCE_QUOTE, "status": rw.STATUS_CLOSED,
                             "first_seen": date, "history": [], "linked_work": [], "quote": p,
                             "outcome": outcome, "closed_on": closed_on}


def quote_view(q):
    view = broker.intake(q, snap(D2), receipts=[], quote_report=quote_report(ROW, ROW2, date=D2), new_quote=True,
                         today=D2)
    return [k for k, c in view["candidates"].items() if c.get("source") == rw.SOURCE_QUOTE
            and c.get("status") != rw.STATUS_CLOSED]


def test_the_hygiene_hold_is_the_dead_source_hold():
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed_quote(ROW, "abandoned", "2026-11-20")])}
    assert quote_view(q) == [quote_key(ROW2, D2)]                      # 22 days ago: held
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed_quote(ROW, "rejected", "2026-11-11")])}
    assert quote_view(q) == [quote_key(ROW, D2), quote_key(ROW2, D2)]   # 31 days ago: a new key
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed_quote(ROW, "delivered", "2026-12-11")])}
    assert quote_view(q) == [quote_key(ROW, D2), quote_key(ROW2, D2)]   # delivered, failing again: new work
    q = {"version": 1, "reopen_after_days": 30, "candidates": dict([closed_quote(ROW, "abandoned", "soon")])}
    assert quote_key(ROW, D2) not in quote_view(q)                     # an unreadable date holds


def test_a_settled_ga4_term_reopens_only_after_the_window_as_a_new_key(tmp_path):
    d = tmp_path / "docs" / "demand"
    d.mkdir(parents=True)
    rows = [{"term": "zz9000 board", "searches": 3, "zero_result_searches": 3}]
    q, _ = research_queue.update_queue(research_queue.empty_queue(), rows, [], D0, source="ga4 search_empty",
                                       window={"start": "2026-11-12", "end": D0})
    (d / "research-queue.json").write_text(json.dumps(q))
    empty = {**snap(D0), "items": []}
    start = broker.reserve(d, empty, gh=gh_remote(), today=D0, repo_slug=SLUG, new_pam=False,
                           source_class=rw.CLASS_SEARCH)
    assert start.action == rw.START
    writes: dict = {}
    outs = broker.abandon_exhausted(d, gh=gh_remote(), today=D2, repo_slug=SLUG, writes=writes, expected=None,
                                    source_class=rw.CLASS_SEARCH)
    assert [o.closed for o in outs] == [start.key] and states(d)[start.key] == "abandoned"
    q = json.loads((d / "research-queue.json").read_text())
    q, report = research_queue.update_queue(q, rows, [], "2027-01-10")
    assert report["suppressed_closed"] == ["zz9000 board"]
    q, report = research_queue.update_queue(q, rows, [], "2027-01-11")
    assert report["reopened"] == ["zz9000 board"]
    assert rw.candidate_key(q["candidates"]["zz9000 board"]) != start.key


# --- the later passes keep their closure turn; settles never take it -------------------------------------------

def spy_close(monkeypatch):
    seen = {}
    for name in ("resolver_pass", "universe_pass", "dead_source_pass"):
        real = getattr(demand_run.demand_broker, name)

        def spy(*args, _real=real, _name=name, **kw):
            seen[_name] = kw.get("close", True)
            return _real(*args, **kw)
        monkeypatch.setattr(demand_run.demand_broker, name, spy)
    return seen


def test_the_resolver_universe_and_dead_source_passes_keep_their_close_after_these_settles(tmp_path, monkeypatch):
    d = seed(tmp_path)
    seen = spy_close(monkeypatch)
    run(tmp_path)
    assert states(d)[GSC_KEY] == "abandoned"                           # the search pass did settle
    assert seen == {"resolver_pass": True, "universe_pass": True, "dead_source_pass": True}


def test_a_pass_after_a_closure_still_settles_its_own_exhausted_work(tmp_path):
    d = seed(tmp_path)
    decision = demand_run.Decision(snap(D2), False, "no-op")
    line = demand_run._reserve_work(tmp_path, decision, gh_remote(), NOW2, SLUG, new_pam=True,
                                    source_class=rw.CLASS_PAM, close=False)
    assert states(d)[PAM_KEY] == "abandoned" and f"closed {PAM_KEY} (abandoned)" in line
    assert decision.work_closed is True and decision.closed == [PAM_KEY]   # the queue lands with the receipt
    assert states(d)[GSC_KEY] == "reserved" and states(d)[quote_key(ROW)] == "reserved"


def test_a_reconcile_closure_lands_with_the_run_and_takes_no_later_pass_s_closures():
    # SPEC "Every class closes its own work" (2026-12-22): there is no closing turn; every pass closes its own
    d = demand_run.Decision(snap(D2), False, "no-op")
    demand_run._note_work(d, broker.Outcome(rw.DEFER, "x", "k", changed=True, queue_changed=True,
                                            receipts_changed=True, closed="k", resolution="delivered"))
    assert d.work_closed is True and d.closed == ["k"] and not hasattr(d, "turn_closed")
