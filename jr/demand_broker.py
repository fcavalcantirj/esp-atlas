"""EspAtlas Jr — the demand work broker: the daily reservation step of the demand work consumer
(SPEC-demand-work-consumer.md, Required execution path step 1; Idempotence and failure recovery).

After the daily runner (jr/demand_run.py) mines, `reserve` hands the committed research queue,
the eligible GSC UNRESOLVED items of the fresh snapshot, typed PAM potential identity gaps
and the persisted work receipts to
research_work.plan_work, and records at most ONE new reservation in
`docs/demand/work-receipts.json`, which lands in the demand publication PR when it changed.
When the plan is RECONCILE, jr/demand_closure.py verifies the linked work against this run's mined
snapshot; a delivered or rejected verdict closes the candidate in `research-queue.json` and settles
its receipt, then the broker re-plans once so the next eligible candidate can start the same run.

Bookkeeping only: no catalog write, no PR or branch for the work item, no LLM, and no network
beyond the injected `gh` and `git`: gh lists the deterministic `jr/research-*` branches and their
PRs in all states, keeping each PR's state, and reads a linked PR's merge; git only answers whether
that merge is an ancestor of the mined revision. A listing that fails, is unreadable or may be truncated is
never an empty listing: plan_work then permits nothing. An OPEN PR no live receipt accounts for is
recovered (its open candidate starts first) or defers new work; closed/merged history never blocks.
Rows are never deleted. A reservation only appends; a closure only settles its OWN live receipt
(state + resolution; provenance, attempt and linked work kept) and its own candidate (history
appended) — another candidate, another receipt or a recorded outcome is never rewritten. An
unreadable file or an unknown schema version is preserved byte-for-byte and blocks new work.
Writes are atomic and compare-and-swap: a file that changed since this call read it is never
overwritten (a closure checks both files, closes the queue first, and restores the read bytes
when the receipts write fails — only over its own write, never over a later writer's). A closed
candidate whose receipt is still live (both writes failed) blocks new work until a human settles it.
`writes`, when given, receives the exact bytes of every durable write by file name: the runner stages
a file only while it still holds those bytes, never a later writer's. Ownership is never re-based on
newly observed bytes: every pass (the re-plan after a closure included) first checks the pair against
the bytes this run last left there, and defers without planning, writing or owning over a file
another writer changed (`Outcome.foreign`).

Lock scope: scripts/jr-demand.sh's host-local flock serializes runs on one host, and each run
works in its own fresh worktree. That is not global exactly-once: a reservation is durable once
its demand PR merges; until then a rerun derives the same deterministic work id and branch.
"""
from __future__ import annotations

import copy
import dataclasses
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urlsplit

import demand_closure
import research_queue
import research_work as rw
import pam_leads
import pam_run

RECEIPTS_NAME = "work-receipts.json"
RECEIPTS_VERSION = 1
DEMAND_RELDIR = "docs/demand"
PR_LIST_LIMIT = 100          # a deterministic branch with this many PRs may be truncated: incomplete
GSC_SOURCE = "gsc_query"
GSC_METRICS = ("impressions", "clicks", "position")   # GSC units only — never GA4 counts
GAP_UNRESOLVED = "UNRESOLVED"
RESERVED = "reserved"
RESERVED_BY = "jr/demand_run.py"
PR_OPEN = "OPEN"
PR_STATES = {PR_OPEN, "CLOSED", "MERGED"}                 # gh's PR states; anything else is unreadable


# --- intake ------------------------------------------------------------------------------------

def _gsc_metrics(item: dict) -> dict:
    return {m: item[m] for m in GSC_METRICS
            if isinstance(item.get(m), (int, float)) and not isinstance(item.get(m), bool)}


QUOTE_REPORT_NAME = "quote-report.json"
UNIVERSE_SNAPSHOT = "data/board_universe.json"     # the universe class's committed source (jr/universe_leads.py)
RESOLVER_REPORT_NAME = "resolver-report.json"
SOURCE_REPORT_NAME = "source-report.json"         # the dead_source class's daily report (jr/source_run.py)


def read_quote_report(path: Path) -> dict | None:
    """The daily scripts/check_quotes.py report the demand run writes (`docs/demand/quote-report.json`):
    {version 1, date, complete, records: [{record, id, quotes, urls}]}. None when absent or unreadable;
    an incomplete report (the run stopped before every page answered) starts no new work."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict) or doc.get("version") != 1 or rw._date(doc.get("date")) is None:
        return None
    rows = doc.get("records")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return None
    return doc


def read_resolver_report(path: Path) -> dict | None:
    """The daily resolver report the demand run writes (`docs/demand/resolver-report.json`, jr/resolver_run.py):
    {version 1, date, complete, records: [{vendor, field, missing, records, boards, ...}]} ordered by the gauge.
    None when absent or unreadable; an incomplete report starts no new work."""
    return read_quote_report(path)          # the same envelope; the rows are judged by readable_resolver_provenance


def read_source_report(path: Path) -> dict | None:
    """The daily dead-source report the demand run writes (`docs/demand/source-report.json`, jr/source_run.py):
    {version 1, date, complete, records: [{record, id, dead: [{field, url, detail}]}], dead, counts}. None when absent
    or unreadable; an incomplete report starts no new work."""
    return read_quote_report(path)          # the same envelope; the rows are judged by readable_dead_source_provenance


def _dead_source_candidate(row: dict, report: dict) -> dict | None:
    prov = {**{k: row.get(k) for k in ("record", "id", "dead")}, "report_date": report["date"]}
    if not rw.readable_dead_source_provenance(prov):
        return None
    return {"term": rw.dead_source_term(prov), "source": rw.SOURCE_DEAD, "status": rw.STATUS_NEW,
            "first_seen": report["date"], "history": [], "linked_work": [],
            "snapshot": f"{DEMAND_RELDIR}/{SOURCE_REPORT_NAME}", "dead_source": prov}


def _held_records(queue: dict, today: str | None, source: str = rw.SOURCE_DEAD, field: str = "dead_source") -> set:
    """The records whose `source` work (dead-source; hygiene's quote fixes too, SPEC "Every class settles its own
    exhausted work") closed `rejected` or `abandoned` within the queue's `reopen_after_days` of `today` (SPEC
    "Dead-source work", #2685's hold): no new item for them until then, whatever date a later report carries. A
    delivered record is not held (failing again later is a new lifecycle). An unreadable date holds; no `today`
    holds nothing. `field` is the candidate's provenance field that names the record."""
    if today is None:
        return set()
    window = int(queue.get("reopen_after_days", research_queue.REOPEN_AFTER_DAYS))
    held = set()
    for c in queue["candidates"].values():
        if not isinstance(c, dict):
            continue
        prov, outcome = c.get(field), c.get("outcome")
        if (c.get("source") != source or c.get("status") != rw.STATUS_CLOSED
                or not isinstance(prov, dict) or not isinstance(outcome, dict)
                or outcome.get("status") not in ("rejected", "abandoned")):
            continue
        age = research_queue._days_between(c.get("closed_on"), today)
        if age is None or age < window:
            held.add(prov.get("record"))
    return held


def _resolver_candidate(row: dict, report: dict) -> dict | None:
    prov = {**{k: row.get(k) for k in ("vendor", "field", "missing", "records", "boards")}, "report_date": report["date"]}
    if not rw.readable_resolver_provenance(prov):
        return None
    return {"term": rw.resolver_term(prov), "source": rw.SOURCE_RESOLVER, "status": rw.STATUS_NEW,
            "first_seen": report["date"], "history": [], "linked_work": [],
            "snapshot": f"{DEMAND_RELDIR}/{RESOLVER_REPORT_NAME}", "resolver": prov}


def _held_resolver_gaps(queue: dict, today: str | None) -> set:
    """The vendor × field gaps whose last resolver work closed `rejected` or `abandoned` within the queue's
    `reopen_after_days` of `today`: not work again yet, whatever date a later report carries (the key does, so the
    same gap used to come back under a new key with every report: adafruit form_factor three times, 2026-12-05..10).
    A delivered gap is not held (its remaining boards are a new lifecycle). An unreadable date holds (fails closed);
    no `today` holds nothing."""
    if today is None:
        return set()
    window = int(queue.get("reopen_after_days", research_queue.REOPEN_AFTER_DAYS))
    held = set()
    for c in queue["candidates"].values():
        if not isinstance(c, dict):
            continue
        prov, outcome = c.get("resolver"), c.get("outcome")
        if (c.get("source") != rw.SOURCE_RESOLVER or c.get("status") != rw.STATUS_CLOSED
                or not isinstance(prov, dict) or not isinstance(outcome, dict)
                or outcome.get("status") not in ("rejected", "abandoned")):
            continue
        age = research_queue._days_between(c.get("closed_on"), today)
        if age is None or age < window:
            held.add((prov.get("vendor"), prov.get("field")))
    return held


def _universe_entries(c: dict) -> list:
    prov = c.get("universe") if isinstance(c, dict) else None
    lead = prov.get("lead") if isinstance(prov, dict) else None
    entries = lead.get("entries") if isinstance(lead, dict) else None
    return [e for e in entries if isinstance(e, str)] if isinstance(entries, list) else []


def _held_universe_entries(view: dict, today: str | None) -> set:
    """The universe entries no new item may take (SPEC "Universe work", never twice): those of every open universe
    candidate; of one closed `rejected` or `abandoned` within the queue's `reopen_after_days` of `today` (#2685's
    hold; an unreadable date holds); and of one closed any other way (`delivered`) at any age: that board is in
    the catalog under the id its executor chose, which board_alias may still not match."""
    window = int(view.get("reopen_after_days", research_queue.REOPEN_AFTER_DAYS))
    held = set()
    for c in view["candidates"].values():
        if not isinstance(c, dict) or c.get("source") != rw.SOURCE_UNIVERSE:
            continue
        if c.get("status") == rw.STATUS_CLOSED:
            outcome = c.get("outcome") if isinstance(c.get("outcome"), dict) else {}
            if outcome.get("status") in ("rejected", "abandoned") and today is not None:
                age = research_queue._days_between(c.get("closed_on"), today)
                if age is not None and age >= window:
                    continue
        held.update(_universe_entries(c))
    return held


def _universe_join(view: dict, state, today: str | None) -> None:
    """At most UNIVERSE_MAX_LIVE new universe candidates, in the lead state's order: a lead none of whose entries
    is held, whose term no other source's candidate (any status) and no open universe candidate holds. A lead whose
    provenance is not readable is skipped."""
    if not (isinstance(state, dict) and isinstance(state.get("leads"), list) and rw._date(today)):
        return
    held = _held_universe_entries(view, today)
    terms = {rw.term_key(c.get("term")) for c in view["candidates"].values() if isinstance(c, dict)
             and (c.get("source") != rw.SOURCE_UNIVERSE or c.get("status") != rw.STATUS_CLOSED)}
    added = 0
    for lead in state["leads"]:
        if added >= rw.UNIVERSE_MAX_LIVE:
            break
        try:
            prov = rw.universe_provenance(state, lead, today)
        except (KeyError, TypeError):
            continue
        if not rw.readable_universe_provenance(prov):
            continue
        term = rw.term_key(rw.universe_term(prov))
        if held & set(prov["lead"]["entries"]) or term in terms:
            continue
        key = rw.universe_key(prov)
        if key in view["candidates"]:
            continue
        view["candidates"][key] = {"term": rw.universe_term(prov), "source": rw.SOURCE_UNIVERSE,
                                   "status": rw.STATUS_NEW, "first_seen": today, "history": [], "linked_work": [],
                                   "snapshot": UNIVERSE_SNAPSHOT, "universe": prov}
        held.update(prov["lead"]["entries"])
        terms.add(term)
        added += 1


def _quote_candidate(row: dict, report: dict) -> dict | None:
    quote = {**{k: row.get(k) for k in ("record", "id", "quotes", "urls")}, "report_date": report["date"]}
    if not rw.readable_quote_provenance(quote):
        return None
    return {"term": rw.quote_term(quote), "source": rw.SOURCE_QUOTE, "status": rw.STATUS_NEW,
            "first_seen": report["date"], "history": [], "linked_work": [],
            "snapshot": f"{DEMAND_RELDIR}/{QUOTE_REPORT_NAME}", "quote": quote}


# An address is PARSED, not pattern-matched (reviews of #2893): an e-mail is an RFC 5322 dot-atom local part, "@", a
# host; a web address is what urlsplit reads as a host with no user part, with or without a scheme (http or https),
# port, path, query or fragment. A host is dotted labels of letters, digits and inner hyphens ending in an alphabetic
# label, as a browser's address bar reads it ("freenove.com" is a site; "esp32.c3" and "nodemcu v1.0" are not); a label
# in another script is read in its IDNA form ("bücher.de" is xn--bcher-kva.de), its letters still letters.
_ATEXT = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
_EMAIL = re.compile(rf"{_ATEXT}(?:\.{_ATEXT})*@(?P<host>[^@\s]+)")
_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
_SCHEME = re.compile(r"[a-z][a-z0-9+.-]*://", re.I)                # only where a scheme can be: at the start


def _is_host(host) -> bool:
    try:
        ascii_host = host.casefold().encode("idna").decode("ascii")
        tld = ascii_host.encode("ascii").decode("idna").rsplit(".", 1)[-1]
    except (AttributeError, UnicodeError):             # not a string, or no IDNA host (an empty or overlong label)
        return False
    return _HOST.fullmatch(ascii_host) is not None and len(tld) >= 2 and tld.isalpha()


def is_address(term: str) -> bool:
    """True when the WHOLE term is one e-mail or web address; a query that only contains one ("fnk0104s
    site:www.freenove.com", "fnk0104s,contact@freenove.com") still names a product."""
    t = (term or "").strip()
    if not t or any(c.isspace() for c in t):
        return False
    m = _EMAIL.fullmatch(t)
    if m and _is_host(m["host"]):
        return True
    scheme = _SCHEME.match(t)                          # else read it as a web address ("freenove.com/?email=a@b.c")
    try:
        u = urlsplit(t if scheme or t.startswith("//") else "//" + t)
        u.port                                         # a malformed port makes it no address
        host, user = u.hostname, u.username
    except ValueError:
        return False
    return (not scheme or u.scheme in ("http", "https")) and user is None and _is_host(host)


def _compact(s: str) -> str:
    """Letters and digits of any script, compatibility-folded: "ESP32-S3" and "esp32s3" agree, and a word in another
    script ("ESP32-S3 开发板", a development board) is kept, never dropped (review of #2893)."""
    return "".join(c for c in unicodedata.normalize("NFKC", s or "").casefold() if c.isalnum())


def _has_authority(page: str) -> bool:
    """Whether a scheme-less page names an authority, even an empty one ("///firmware/x"), read as urlsplit reads it
    (leading C0 controls and spaces stripped, tabs and newlines removed); urlsplit itself returns "" for both."""
    return page.lstrip("".join(map(chr, range(0x21)))).translate({ord(c): None for c in "\t\r\n"}).startswith("//")


def answered_search_term(item: dict) -> str | None:
    """Why an UNRESOLVED GSC term is no catalog work, or None (SPEC-demand-work-consumer "Selection"). Every GSC
    query lands on one of our pages, and that page tells what the searcher already got (measured 2026-12-16: of the
    7 GSC terms ever admitted, the one that became a board, "fnk0104s", landed on a chip hub; the 6 that delivered
    nothing were an e-mail address, firmware questions answered by that firmware's page, and chip spellings that
    landed on that very chip's page). Read from the snapshot item alone: deterministic, no catalog read."""
    term = item.get("term") if isinstance(item.get("term"), str) else ""
    if is_address(term):
        return "an address, not a product name"
    page = item.get("landing_page") if isinstance(item.get("landing_page"), str) else ""
    try:
        u = urlparse(page)
        u.port                             # a malformed authority makes the whole page unreadable
        parts = [p for p in u.path.split("/") if p] if u.hostname or not (u.scheme or _has_authority(page)) else []
    except ValueError:                     # an unreadable landing page says nothing (reviews of #2893)
        parts = []
    if len(parts) == 2 and parts[0] == "firmware":
        return f"a firmware question its own page answers (/firmware/{parts[1]})"
    if len(parts) == 2 and parts[0] == "parts":
        page, said = _compact(parts[1]), _compact(term)
        if said and said in {page, page.replace("esp32", "esp", 1)}:
            return f"the name of the page it landed on (/parts/{parts[1]})"
    return None


def _gsc_candidate(item, snap: dict) -> dict | None:
    """A `new` candidate for an UNRESOLVED GSC demand item, in GSC's own units, or None (also when the item's own
    landing page already answers it: answered_search_term)."""
    if not isinstance(item, dict) or item.get("gap") != GAP_UNRESOLVED or item.get("resolved"):
        return None
    if answered_search_term(item):
        return None
    sources = item.get("source") if isinstance(item.get("source"), list) else [item.get("source")]
    metrics = _gsc_metrics(item)
    if GSC_SOURCE not in sources or not rw.term_key(item.get("term")) or not item.get("first_seen") or not metrics:
        return None
    return {"term": item["term"], "status": rw.STATUS_NEW, "source": GSC_SOURCE,
            "first_seen": item["first_seen"], "last_seen": item.get("last_seen"),
            "window": copy.deepcopy(snap.get("window")), "metrics": metrics,
            "linked_work": [], "history": [], "snapshot": f"{DEMAND_RELDIR}/{snap.get('date')}.json"}


def intake(queue, snap: dict, *, pam_state=None, receipts=(), new_pam=True,
           recovering_pam_keys=(), quote_report=None, new_quote=False, resolver_report=None,
           new_resolver=False, today: str | None = None, universe_state=None, source_report=None,
           new_source=False) -> dict | None:
    """The broker's view: the committed queue's candidates plus each eligible GSC UNRESOLVED item
    whose term the queue does not already hold (the queue carries lifecycle state, so it wins).
    Typed feed gaps join behind search demand; original PAM lifecycle snapshots recover first.
    `universe_state` (jr/universe_leads.py) joins at most UNIVERSE_MAX_LIVE new universe leads.
    An unreadable queue is passed through for plan_work to refuse. Inputs are never mutated."""
    if not isinstance(queue, dict) or not isinstance(queue.get("candidates"), dict):
        return queue
    view = copy.deepcopy(queue)
    known = {rw.term_key(c.get("term")) for c in view["candidates"].values() if isinstance(c, dict)}
    for item in (snap or {}).get("items") or []:
        c = _gsc_candidate(item, snap)
        if c and rw.term_key(c["term"]) not in known:
            known.add(rw.term_key(c["term"]))
            view["candidates"][rw.term_key(c["term"])] = c
    # Preserve reserved market work even when the latest feed no longer lists it
    # or now matches the catalog. A fresh discovery list never erases its lifecycle.
    for receipt in receipts:
        # resolver too (review BLOCK of #2137): its report is rewritten almost daily with a new date, so a live
        # reservation must not lose its candidate and turn into an orphan that DEFERs every class
        if isinstance(receipt, dict) and receipt.get("source") in (rw.SOURCE_PAM, rw.SOURCE_QUOTE, rw.SOURCE_RESOLVER,
                                                                    rw.SOURCE_UNIVERSE, rw.SOURCE_DEAD):
            c = receipt.get("candidate")
            if isinstance(c, dict) and rw.candidate_key(c) == receipt.get("key"):
                view["candidates"].setdefault(receipt["key"], copy.deepcopy(c))
    # Hygiene (2026-11-17): a record the daily quote report lists as FAIL is one work item, unless that
    # record already has open quote work (a later report naming it again is the same job, not a second), or its
    # last quote work closed rejected/abandoned within the reopen window (2026-12-12: the pass settles it itself).
    if new_quote and isinstance(quote_report, dict) and quote_report.get("complete") is True:
        open_records = {c["quote"]["record"] for c in view["candidates"].values()
                        if isinstance(c, dict) and c.get("source") == rw.SOURCE_QUOTE
                        and c.get("status") != rw.STATUS_CLOSED and isinstance(c.get("quote"), dict)}
        open_records |= _held_records(view, today, rw.SOURCE_QUOTE, "quote")
        for row in quote_report.get("records") or []:
            c = _quote_candidate(row, quote_report)
            if c and c["quote"]["record"] not in open_records:
                open_records.add(c["quote"]["record"])
                view["candidates"].setdefault(rw.quote_key(c["quote"]), c)
    # Resolver work (2026-11-17): the gauge's top vendor × field gaps become CODE items, in the report's
    # order (boards missing, then page demand); a vendor × field with open resolver work is never twice.
    if new_resolver and isinstance(resolver_report, dict) and resolver_report.get("complete") is True:
        open_gaps = {(c["resolver"]["vendor"], c["resolver"]["field"]) for c in view["candidates"].values()
                     if isinstance(c, dict) and c.get("source") == rw.SOURCE_RESOLVER
                     and c.get("status") != rw.STATUS_CLOSED and isinstance(c.get("resolver"), dict)}
        open_gaps |= _held_resolver_gaps(view, today)
        for row in resolver_report.get("records") or []:
            c = _resolver_candidate(row, resolver_report)
            if c and (c["resolver"]["vendor"], c["resolver"]["field"]) not in open_gaps:
                open_gaps.add((c["resolver"]["vendor"], c["resolver"]["field"]))
                view["candidates"].setdefault(rw.resolver_key(c["resolver"]), c)
    # Universe work (2026-12-12): registry boards the catalog lacks, after every live item was restored above.
    _universe_join(view, universe_state, today)
    # Dead-source work (2026-12-12): a record whose cited url was DEAD on two daily runs is one fix item, unless it
    # already has open dead-source work or its last one closed rejected/abandoned within the reopen window.
    if new_source and isinstance(source_report, dict) and source_report.get("complete") is True:
        open_records = {c["dead_source"]["record"] for c in view["candidates"].values()
                        if isinstance(c, dict) and c.get("source") == rw.SOURCE_DEAD
                        and c.get("status") != rw.STATUS_CLOSED and isinstance(c.get("dead_source"), dict)}
        open_records |= _held_records(view, today)
        for row in source_report.get("records") or []:
            c = _dead_source_candidate(row, source_report)
            if c and c["dead_source"]["record"] not in open_records:
                open_records.add(c["dead_source"]["record"])
                view["candidates"].setdefault(rw.dead_source_key(c["dead_source"]), c)
    if pam_state is not None:
        handled = {r.get("key") for r in receipts if isinstance(r, dict)}
        recovering = set(recovering_pam_keys)
        for lead in pam_leads.candidate_leads(pam_state, handled_keys=handled, recovering_keys=recovering):
            if not new_pam and lead["key"] not in recovering:
                continue
            # An exact search identity owns its work; the feed must not create a
            # parallel market job for it. Primary-source validation still follows.
            if rw.term_key(lead["name_hint"]) in known and lead["key"] not in recovering:
                continue
            original = next(x for x in pam_state["leads"] if x["source_id"] == lead["source_id"])
            c = {"term": lead["name_hint"], "source": rw.SOURCE_PAM, "status": rw.STATUS_NEW,
                 "first_seen": lead["provenance"]["checked_at"][:10], "history": [], "linked_work": [],
                 "snapshot": pam_run.STATE_PATH,
                 "feed": {**copy.deepcopy(lead["provenance"]), "lead": copy.deepcopy(original)}}
            view["candidates"].setdefault(lead["key"], c)
    return view


def _branch(candidate: dict) -> str | None:
    key = rw.candidate_key(candidate)
    return rw.branch_for(key) if key else None


# --- the remote listing ------------------------------------------------------------------------

@dataclass
class Remote:
    complete: bool
    reason: str = ""
    branches: set = field(default_factory=set)
    prs: dict = field(default_factory=dict)        # branch -> [{"url", "state", "number"}, …] in all states

    def urls(self, branch: str) -> list:
        return [pr["url"] for pr in self.prs.get(branch, [])]

    def open_branches(self) -> set:
        return {b for b, prs in self.prs.items() if any(pr["state"] == PR_OPEN for pr in prs)}


def _json_pages(text: str) -> list | None:
    """`gh api --paginate` output: one or more JSON arrays back to back, or None. Empty output is
    unreadable, never an empty listing (an empty listing is `[]`)."""
    decoder, pages, i = json.JSONDecoder(), [], 0
    text = text.strip()
    while i < len(text):
        try:
            page, i = decoder.raw_decode(text, i)
        except ValueError:
            return None
        if not isinstance(page, list):
            return None
        pages.append(page)
        while i < len(text) and text[i].isspace():
            i += 1
    return [entry for page in pages for entry in page] if pages else None


def _remote_branches(gh, repo_slug: str | None) -> set | None:
    slug = repo_slug or "{owner}/{repo}"
    p = gh("api", f"repos/{slug}/git/matching-refs/heads/{rw.BRANCH_PREFIX}", "--paginate")
    refs = _json_pages(getattr(p, "stdout", "") or "") if getattr(p, "returncode", 1) == 0 else None
    prefix = f"refs/heads/{rw.BRANCH_PREFIX}"
    if refs is None or not all(isinstance(r, dict) and str(r.get("ref", "")).startswith(prefix) for r in refs):
        return None
    return {r["ref"].removeprefix("refs/heads/") for r in refs}


def _branch_prs(gh, branch: str) -> list | None:
    p = gh("pr", "list", "--head", branch, "--state", "all", "--limit", str(PR_LIST_LIMIT),
           "--json", "number,url,state,headRefName")
    if getattr(p, "returncode", 1) != 0:
        return None
    try:
        prs = json.loads(getattr(p, "stdout", "") or "")
    except ValueError:
        return None
    if not isinstance(prs, list) or len(prs) >= PR_LIST_LIMIT:
        return None
    if not all(isinstance(pr, dict) and pr.get("headRefName") == branch and isinstance(pr.get("url"), str)
               and pr["url"].strip() and isinstance(pr.get("state"), str) and pr["state"] in PR_STATES
               for pr in prs):
        return None
    return [{"url": pr["url"], "state": pr["state"], "number": pr.get("number")} for pr in prs]


def remote_listing(gh, branches, repo_slug: str | None = None) -> Remote:
    """Every deterministic branch on the remote plus the PRs, in all states, of those branches and
    of every branch this run could act on. Complete only when every call was readable."""
    remote = _remote_branches(gh, repo_slug)
    if remote is None:
        return Remote(False, "deterministic branch listing failed or unreadable")
    prs = {}
    for branch in sorted(set(branches) | remote):
        listed = _branch_prs(gh, branch)
        if listed is None:
            return Remote(False, f"PR listing for {branch} failed, unreadable or truncated")
        prs[branch] = listed
    return Remote(True, branches=remote, prs=prs)


# --- the receipts file -------------------------------------------------------------------------

def _load_receipts(raw: bytes | None) -> dict | None:
    if raw is None:
        return {"version": RECEIPTS_VERSION, "receipts": []}
    try:
        doc = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("receipts"), list):
        return None
    version = doc.get("version")
    return doc if type(version) is int and version == RECEIPTS_VERSION else None   # unknown schema: refuse


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _load_queue_bytes(raw: bytes | None):
    """The parsed queue: absent is an empty queue, unreadable None."""
    if raw is None:
        return research_queue.empty_queue()
    try:
        return json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None


def _load_queue(demand_dir: Path):
    """(raw bytes, parsed queue): an absent file is an empty queue, an unreadable one None."""
    raw = _read(demand_dir / research_queue.QUEUE_NAME)
    return raw, _load_queue_bytes(raw)


def inconsistent_closures(queue_raw: bytes | None, receipts_raw: bytes | None) -> list[str]:
    """research_work.inconsistent_closures over the two files' bytes; unreadable files yield []
    (each is refused on its own)."""
    queue = _load_queue_bytes(queue_raw)
    doc = _load_receipts(receipts_raw)
    return rw.inconsistent_closures(queue, doc["receipts"]) if doc is not None and queue is not None else []


def one_sided_closures(queue_raw: bytes | None, receipts_raw: bytes | None,
                       base_receipts_raw: bytes | None) -> list[str]:
    """research_work.one_sided_closures over the pair's bytes, against the receipts it was settled
    from; unreadable files yield [] (each is refused on its own)."""
    queue = _load_queue_bytes(queue_raw)
    doc, base = _load_receipts(receipts_raw), _load_receipts(base_receipts_raw)
    if doc is None or queue is None:
        return []
    return rw.one_sided_closures(queue, doc["receipts"], base["receipts"] if base is not None else ())


# --- reserve -----------------------------------------------------------------------------------

@dataclass
class Outcome:
    action: str
    reason: str = ""
    key: str = ""
    phase: str = ""
    changed: bool = False            # any bookkeeping file written
    queue_changed: bool = False      # research-queue.json: a closed candidate
    receipts_changed: bool = False   # work-receipts.json: a reservation or a settled receipt
    closed: str = ""                 # the work key this call closed, before re-planning once
    resolution: str = ""             # delivered | rejected, for `closed`
    foreign: tuple = ()              # pair files another writer changed under this call: never built on

    def line(self) -> str:
        if self.action == rw.START and self.receipts_changed:
            head = f"reserved {self.key} ({self.phase})"
        else:
            head = " ".join(filter(None, [self.action, self.key])) + f": {self.reason}"
        return f"closed {self.closed} ({self.resolution}); then {head}" if self.closed else head


def _receipt(work: rw.Work, candidate: dict, remote: Remote, today: str) -> dict:
    prs = remote.urls(work.branch)
    receipt = {"key": work.key, "branch": work.branch, "term": work.term, "phase": work.phase,
               "state": RESERVED, "started_on": today, "source": work.source,
               "linked_work": list(dict.fromkeys([*work.linked_work, *prs]))}
    if work.source == rw.SOURCE_PAM:
        receipt.update(feed=copy.deepcopy(work.feed), candidate=copy.deepcopy(candidate))
    elif work.source == rw.SOURCE_QUOTE:
        receipt.update(quote=copy.deepcopy(work.quote), candidate=copy.deepcopy(candidate))
    elif work.source == rw.SOURCE_RESOLVER:
        receipt.update(resolver=copy.deepcopy(work.resolver), candidate=copy.deepcopy(candidate))
    elif work.source == rw.SOURCE_UNIVERSE:
        receipt.update(universe=copy.deepcopy(work.universe), candidate=copy.deepcopy(candidate))
    elif work.source == rw.SOURCE_DEAD:
        receipt.update(dead_source=copy.deepcopy(work.dead_source), candidate=copy.deepcopy(candidate))
    else:
        receipt.update(window=copy.deepcopy(work.window), metrics=copy.deepcopy(work.metrics))
    if prs:
        receipt["pr_url"] = prs[0]          # created before a local save: recover it, never recreate
    receipt["provenance"] = {
        "snapshot": candidate.get("snapshot") or f"{DEMAND_RELDIR}/{research_queue.QUEUE_NAME}",
        "opened_on": rw.opened_on(candidate), "status": candidate.get("status"),
        **({"classification": candidate["classification"]} if "classification" in candidate else {}),
        "remote": {"branch": work.branch in remote.branches, "prs": prs},
        "reserved_by": RESERVED_BY}
    return receipt


def _candidate_for(view: dict, key: str) -> dict:
    return next(c for c in view["candidates"].values()
                if isinstance(c, dict) and _branch(c) == rw.branch_for(key))


@dataclass(frozen=True)
class _Closer:
    """What a RECONCILE closure observes with: this run's miner revision, git and clock; and the
    caller's list that receives the explicit closure result once both files are durable."""
    git: object
    mined_revision: str | None
    now: datetime
    closures: list | None = None
    fetch: object = None              # the live getter a catalog_search closure reads through


def reserve(demand_dir: Path, snap: dict, *, gh, today: str, repo_slug: str | None = None,
            new_pam: bool = True, git=None, mined_revision: str | None = None,
            now: datetime | None = None, close: bool = True, closures: list | None = None,
            writes: dict | None = None, expected: dict | None = None, fetch=None,
            source_class: str | None = None, new_quote: bool = False, new_resolver: bool = False,
            skip: frozenset = frozenset(), universe=None, new_source: bool = False) -> Outcome:
    """Plan one action over the committed queue + snapshot + feed state + receipts. START appends ONE
    reservation atomically. RECONCILE verifies the linked work (jr/demand_closure.py) against `snap`,
    which must be the snapshot this run just mined at `mined_revision`; a delivered or rejected
    verdict closes the candidate in both files, then the broker re-plans ONCE so the next eligible
    candidate can START under every gate. `close=False` only reconciles (a run's later pass after a
    closure). Every other action leaves both files untouched. `closures`, when given, receives the
    closure's own Outcome the moment both files are durable, before the re-plan: a caller still
    knows of the closure if the re-plan raises, without guessing from file bytes. `writes`, when given,
    maps each file this call durably wrote to the exact bytes it wrote, the moment they are durable.
    `expected`, when given, maps each pair file to the bytes the caller last left there (None: absent).
    Every pass — this one and the re-plan after a closure, which expects the closure's own writes —
    first checks the pair it read against what it expects: a file another writer changed is never
    planned over, written or owned; the pass defers naming it in `Outcome.foreign`. `fetch` is the
    live getter a catalog_search closure reads the public site through (demand_closure.default_fetch
    in production); without one such work stays pending. `source_class` (research_work.CLASS_SEARCH
    or CLASS_PAM) narrows this pass — and the re-plan after a closure — to one daily-slot class. `universe`
    (jr/universe_leads.py's lead state) lets new universe leads join the view; `new_source` (a complete dead-source
    report this run) lets its records join."""
    if source_class is not None and source_class not in rw.CLASSES:
        raise ValueError(f"unknown work source class {source_class!r}: one of {sorted(rw.CLASSES)}")
    closer = _Closer(git, mined_revision, now or datetime.now(timezone.utc), closures, fetch) if close else None
    return _reserve(Path(demand_dir), snap, gh=gh, today=today, repo_slug=repo_slug, new_pam=new_pam,
                    closer=closer, writes={} if writes is None else writes, expected=expected,
                    source_class=source_class, new_quote=new_quote, new_resolver=new_resolver, skip=skip,
                    universe=universe, new_source=new_source)


def abandon_exhausted(demand_dir: Path, *, gh, today: str, repo_slug: str | None, writes: dict,
                      expected: dict | None, source_class: str = rw.CLASS_RESOLVER) -> list[Outcome]:
    """Work of `source_class` (resolver #2464; universe and dead-source; search, PAM and hygiene since 2026-12-12, SPEC
    "Every class settles its own exhausted work") whose research window is over (rw.exhausted: no PR on main after
    MAX_WORK_DAYS UTC days) and that left no trace on the remote (no deterministic branch, no PR in any state, listing
    complete) is settled `abandoned` through jr/work_record.py, the one write path: the receipt turns terminal and its
    candidate closes, so the class's holds apply to it. Anything uncertain settles nothing and is named."""
    import work_record                                  # it imports this module: resolved at call time
    demand_dir = Path(demand_dir)
    qpath, rpath = demand_dir / research_queue.QUEUE_NAME, demand_dir / RECEIPTS_NAME
    lost = _foreign(expected, {research_queue.QUEUE_NAME: _read(qpath), RECEIPTS_NAME: _read(rpath)})
    if lost:
        return [lost]
    doc = _load_receipts(_read(rpath))
    if doc is None or not all(rw._readable_receipt(r) for r in doc["receipts"]):
        return []                                       # the planning pass names the corrupt pair
    stale = [r for r in doc["receipts"] if rw.class_of(r.get("source")) == source_class and rw.exhausted(r, today)]
    if not stale:
        return []
    remote = remote_listing(gh, {r["branch"] for r in stale}, repo_slug)
    if not remote.complete:
        return [Outcome(rw.DEFER, f"exhausted {source_class} work not settled: {remote.reason}")]
    outs = []
    for r in stale:
        if r["branch"] in remote.branches or remote.prs.get(r["branch"]):
            outs.append(Outcome(rw.DEFER, f"exhausted, but {r['branch']} has remote work: not settled", r["key"]))
            continue
        reason = f"research window over: no PR in {rw.MAX_WORK_DAYS} UTC days (started {r['started_on']})"
        try:
            work_record.settle(demand_dir, r["key"], state="abandoned", reason=reason, today=today)
        except work_record.RecordError as e:
            outs.append(Outcome(rw.DEFER, f"settle refused: {e}", r["key"]))
            continue
        writes.update({research_queue.QUEUE_NAME: _read(qpath), RECEIPTS_NAME: _read(rpath)})
        outs.append(Outcome(rw.DEFER, reason, r["key"], changed=True, queue_changed=True, receipts_changed=True,
                            closed=r["key"], resolution="abandoned"))
    return outs


def resolver_pass(demand_dir: Path, snap: dict, *, gh, today: str, repo_slug: str | None = None, git=None,
                  mined_revision: str | None = None, now: datetime | None = None, fetch=None,
                  writes: dict | None = None, expected: dict | None = None, closures: list | None = None,
                  new_resolver: bool = False, close: bool = True) -> list[Outcome]:
    """The demand job's resolver class pass (2026-12-05): first exhausted resolver work is settled `abandoned`
    (abandon_exhausted), then EVERY live resolver item is reconciled, each by its own resolver_live verdict:
    a PENDING one is skipped for the rest of the pass instead of holding the class, so the next one is
    checked and the class may still start its one new item a day. Returns each step's Outcome in order.
    `close=False` (an earlier pass of this run already closed an item: a run's closures stay with the first pass
    that closes) keeps the pass exactly as before: one plan, no closure, nothing settled."""
    writes = {} if writes is None else writes
    if not close:
        return [reserve(demand_dir, snap, gh=gh, today=today, repo_slug=repo_slug, new_pam=False, git=git,
                        mined_revision=mined_revision, now=now, close=False, closures=closures, writes=writes,
                        expected=expected, fetch=fetch, source_class=rw.CLASS_RESOLVER, new_resolver=new_resolver)]
    base = dict(expected) if expected is not None else None

    def now_expected():
        return None if base is None else {n: writes.get(n, base.get(n)) for n in base}

    outs = abandon_exhausted(Path(demand_dir), gh=gh, today=today, repo_slug=repo_slug, writes=writes,
                             expected=now_expected())
    if any(o.foreign for o in outs):
        return outs
    skip: set = set()
    for _ in range(len(_read_receipt_keys(Path(demand_dir))) + 2):
        out = reserve(demand_dir, snap, gh=gh, today=today, repo_slug=repo_slug, new_pam=False, git=git,
                      mined_revision=mined_revision, now=now, close=True, closures=closures, writes=writes,
                      expected=now_expected(), fetch=fetch, source_class=rw.CLASS_RESOLVER,
                      new_resolver=new_resolver, skip=frozenset(skip))
        outs.append(out)
        if out.closed:
            continue                                    # closed one: plan again over the pair it wrote
        if out.action == rw.RECONCILE and out.key and out.key not in skip:
            skip.add(out.key)                           # verified this pass and still pending
            continue
        break
    return outs


def dead_source_pass(demand_dir: Path, snap: dict, *, gh, today: str, repo_slug: str | None = None, git=None,
                     mined_revision: str | None = None, now: datetime | None = None, fetch=None,
                     writes: dict | None = None, expected: dict | None = None, closures: list | None = None,
                     new_source: bool = False, close: bool = True) -> list[Outcome]:
    """The demand job's dead-source class pass (2026-12-12, SPEC "Dead-source work"), the resolver pass's shape:
    exhausted dead-source work with no remote trace is settled `abandoned` (abandon_exhausted: no person settles
    it), then EVERY live item is reconciled by its own catalog_source verdict, a PENDING one skipped for the rest of
    the pass, so the class may still start its one new item a day. `close=False` (an earlier pass of this run already
    closed an item) is one plan, no closure, nothing settled. Returns each step's Outcome in order."""
    writes = {} if writes is None else writes
    if not close:
        return [reserve(demand_dir, snap, gh=gh, today=today, repo_slug=repo_slug, new_pam=False, git=git,
                        mined_revision=mined_revision, now=now, close=False, closures=closures, writes=writes,
                        expected=expected, fetch=fetch, source_class=rw.CLASS_DEAD_SOURCE, new_source=new_source)]
    base = dict(expected) if expected is not None else None

    def now_expected():
        return None if base is None else {n: writes.get(n, base.get(n)) for n in base}

    outs = abandon_exhausted(Path(demand_dir), gh=gh, today=today, repo_slug=repo_slug, writes=writes,
                             expected=now_expected(), source_class=rw.CLASS_DEAD_SOURCE)
    if any(o.foreign for o in outs):
        return outs
    skip: set = set()
    for _ in range(len(_read_receipt_keys(Path(demand_dir))) + 2):
        out = reserve(demand_dir, snap, gh=gh, today=today, repo_slug=repo_slug, new_pam=False, git=git,
                      mined_revision=mined_revision, now=now, close=True, closures=closures, writes=writes,
                      expected=now_expected(), fetch=fetch, source_class=rw.CLASS_DEAD_SOURCE,
                      new_source=new_source, skip=frozenset(skip))
        outs.append(out)
        if out.closed:
            continue                                    # closed one: plan again over the pair it wrote
        if out.action == rw.RECONCILE and out.key and out.key not in skip:
            skip.add(out.key)                           # verified this pass and still pending
            continue
        break
    return outs


def universe_pass(demand_dir: Path, snap: dict, *, gh, today: str, repo_slug: str | None = None, git=None,
                  mined_revision: str | None = None, now: datetime | None = None, fetch=None,
                  writes: dict | None = None, expected: dict | None = None, closures: list | None = None,
                  universe=None, close: bool = True) -> list[Outcome]:
    """The demand job's universe class pass (2026-12-12, SPEC "Universe work"): exhausted universe work with no
    remote trace is settled `abandoned` (as the resolver pass), then every live universe item is reconciled or
    resumed and skipped for the rest of the pass, so none holds the class, and new items start while fewer than
    UNIVERSE_MAX_LIVE are live: no daily cap. `universe` is jr/universe_leads.py's lead state (None: nothing new
    starts). `close=False` (an earlier pass of this run already closed an item) settles and closes nothing.
    Returns each step's Outcome in order."""
    writes = {} if writes is None else writes
    base = dict(expected) if expected is not None else None

    def now_expected():
        return None if base is None else {n: writes.get(n, base.get(n)) for n in base}

    outs = []
    if close:
        outs = abandon_exhausted(Path(demand_dir), gh=gh, today=today, repo_slug=repo_slug, writes=writes,
                                 expected=now_expected(), source_class=rw.CLASS_UNIVERSE)
        if any(o.foreign for o in outs):
            return outs
    skip: set = set()
    known = len(_read_receipt_keys(Path(demand_dir)))
    # A bound, never the stop: each live item is planned once, each start once, and a closure frees a slot.
    for _ in range(2 * known + 2 * rw.UNIVERSE_MAX_LIVE + 2):
        out = reserve(demand_dir, snap, gh=gh, today=today, repo_slug=repo_slug, new_pam=False, git=git,
                      mined_revision=mined_revision, now=now, close=close, closures=closures, writes=writes,
                      expected=now_expected(), fetch=fetch, source_class=rw.CLASS_UNIVERSE,
                      skip=frozenset(skip), universe=universe)
        outs.append(out)
        if out.action == rw.START and out.receipts_changed:
            skip.add(out.key)                           # just reserved: held for the rest of the pass
            continue                                    # plan again over the pair it wrote
        if out.closed:
            continue
        if out.action in (rw.RECONCILE, rw.RESUME) and out.key and out.key not in skip:
            skip.add(out.key)                           # live and held this pass, never holds the class
            continue
        break
    return outs


def _read_receipt_keys(demand_dir: Path) -> list:
    doc = _load_receipts(_read(demand_dir / RECEIPTS_NAME))
    return [r.get("key") for r in (doc or {}).get("receipts") or [] if isinstance(r, dict)]


def _writer_bytes(doc: dict) -> bytes:
    """What research_queue.write_queue puts on disk for `doc`."""
    return (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode()


def _write_closure(demand_dir: Path, closure: demand_closure.Closure, doc: dict,
                   queue_raw: bytes | None, receipts_raw: bytes | None, writes: dict) -> str:
    """Both files through the queue's atomic writer, under START's compare-and-swap guard extended to
    the queue. The queue closes first: a settled receipt beside a linked candidate would RECONCILE
    every run. The receipts are checked again right before their write: a foreign edit that landed
    while the queue was written is kept. A refused or failed receipts write restores the queue's read
    bytes, but only while the queue still holds exactly the bytes this call wrote: a later writer's
    queue is never overwritten. Returns the problem, or "" once both are durable — then `writes`
    holds the exact bytes written."""
    qpath, rpath = demand_dir / research_queue.QUEUE_NAME, demand_dir / RECEIPTS_NAME
    if _read(qpath) != queue_raw or _read(rpath) != receipts_raw:
        return f"{research_queue.QUEUE_NAME} or {RECEIPTS_NAME} changed during the run: not overwritten"
    queue_bytes = _writer_bytes(closure.queue)
    try:
        research_queue.write_queue(closure.queue, qpath)
    except OSError as e:
        return f"{research_queue.QUEUE_NAME} write failed, both previous files kept: {e}"
    if not closure.receipts_changed:
        writes[research_queue.QUEUE_NAME] = queue_bytes
        return ""
    receipts_bytes = _writer_bytes({**doc, "receipts": closure.receipts})
    if _read(rpath) != receipts_raw:
        return _undo_queue(qpath, queue_raw, queue_bytes, f"{RECEIPTS_NAME} changed during the closure")
    try:
        research_queue.write_queue({**doc, "receipts": closure.receipts}, rpath)
    except OSError as e:
        return _undo_queue(qpath, queue_raw, queue_bytes, f"{RECEIPTS_NAME} write failed ({e})")
    writes.update({research_queue.QUEUE_NAME: queue_bytes, RECEIPTS_NAME: receipts_bytes})
    return ""


def _undo_queue(qpath: Path, queue_raw: bytes | None, queue_bytes: bytes, why: str) -> str:
    """Restore the queue's read bytes once `why` stopped a closure after its queue write — only while
    the queue still holds this call's own write. Returns the problem to report."""
    if _read(qpath) != queue_bytes:
        return f"{why}; {research_queue.QUEUE_NAME} changed after the closure wrote it: not restored"
    try:
        research_queue.write_bytes(queue_raw, qpath)
    except OSError as again:
        return f"{why}; queue left closed, restore failed: {again}"
    return f"{why}: both previous files kept, not overwritten"


def _close(demand_dir: Path, snap: dict, plan: rw.Plan, reason: str, state: dict, *, gh, today: str,
           repo_slug, new_pam: bool, closer: _Closer, writes: dict, source_class: str | None = None,
           new_quote: bool = False, new_resolver: bool = False, skip: frozenset = frozenset(),
           universe=None, new_source: bool = False) -> Outcome:
    key = plan.work.key
    if len(state["remote"].prs.get(plan.work.branch, [])) > 1:      # START's duplicate check, before any verdict
        return Outcome(rw.DEFER, f"duplicate remote PRs on {plan.work.branch}: no closure", key)
    closure = demand_closure.resolve(state["queue"], state["receipts"], key, snap, gh=gh, git=closer.git,
                                     mined_revision=closer.mined_revision, today=today, now=closer.now,
                                     fetch=closer.fetch)
    if closure.status == demand_closure.PENDING:
        return Outcome(rw.RECONCILE, f"{reason}; {closure.reason}", key)
    problem = _write_closure(demand_dir, closure, state["doc"], state["queue_raw"], state["raw"], writes)
    if problem:
        return Outcome(rw.DEFER, problem, key)       # no closure: demand_run lands nothing for it
    if closer.closures is not None:
        closer.closures.append(Outcome(rw.DEFER, "the re-plan after the closure did not finish", changed=True,
                                       queue_changed=True, receipts_changed=closure.receipts_changed,
                                       closed=key, resolution=closure.status))
    own = {research_queue.QUEUE_NAME: writes[research_queue.QUEUE_NAME],
           RECEIPTS_NAME: writes[RECEIPTS_NAME] if closure.receipts_changed else state["raw"]}
    following = _reserve(demand_dir, snap, gh=gh, today=today, repo_slug=repo_slug, new_pam=new_pam,
                         closer=None, writes=writes, expected=own,   # re-plan ONCE, only over its own bytes
                         source_class=source_class, new_quote=new_quote, new_resolver=new_resolver, skip=skip,
                         universe=universe, new_source=new_source)
    return dataclasses.replace(following, changed=True, queue_changed=True,
                               receipts_changed=following.receipts_changed or closure.receipts_changed,
                               closed=key, resolution=closure.status)


def _foreign(expected: dict | None, read: dict) -> Outcome | None:
    """A DEFER naming each pair file whose bytes, as this pass read them, are not what the caller
    expects there; None when every expected file holds its expected bytes."""
    lost = tuple(n for n in (research_queue.QUEUE_NAME, RECEIPTS_NAME)
                 if expected is not None and n in expected and read[n] != expected[n])
    if not lost:
        return None
    return Outcome(rw.DEFER, f"{' and '.join(lost)} changed by another writer during the run: "
                             "preserved, never planned over", foreign=lost)


def _reserve(demand_dir: Path, snap: dict, *, gh, today: str, repo_slug: str | None,
             new_pam: bool, closer: _Closer | None, writes: dict, expected: dict | None = None,
             source_class: str | None = None, new_quote: bool = False, new_resolver: bool = False,
             skip: frozenset = frozenset(), universe=None, new_source: bool = False) -> Outcome:
    path = Path(demand_dir) / RECEIPTS_NAME
    raw = _read(path)
    queue_raw, queue = _load_queue(Path(demand_dir))
    lost = _foreign(expected, {research_queue.QUEUE_NAME: queue_raw, RECEIPTS_NAME: raw})
    if lost:
        return lost
    doc = _load_receipts(raw)
    if doc is None:
        return Outcome(rw.DEFER, f"unreadable {RECEIPTS_NAME} or not schema version {RECEIPTS_VERSION}: "
                                 "preserved, no new reservation")
    receipts = doc["receipts"]
    if not all(rw._readable_receipt(r) for r in receipts):
        return Outcome(rw.DEFER, "corrupt work receipt: preserved, no new reservation")
    pam_error = ""
    try:
        pam_state = pam_run.read_state(Path(demand_dir) / "pam-leads.json")
        if pam_state is not None:
            pam_leads.candidate_leads(pam_state)  # validate cache before it joins shared policy
    except (ValueError, OSError, pam_leads.FeedError):
        pam_state = None
        pam_error = "PAM state unreadable; no new feed work" if new_pam else ""
    quote_report = read_quote_report(Path(demand_dir) / QUOTE_REPORT_NAME)
    quote_error = ("quote report unreadable or absent; no new hygiene work"
                   if new_quote and quote_report is None else "")
    resolver_report = read_resolver_report(Path(demand_dir) / RESOLVER_REPORT_NAME)
    resolver_error = ("resolver report unreadable or absent; no new resolver work"
                      if new_resolver and resolver_report is None else "")
    source_report = read_source_report(Path(demand_dir) / SOURCE_REPORT_NAME)
    source_error = ("source report unreadable or absent; no new dead-source work"
                    if new_source and source_report is None else "")
    view = intake(queue, snap, receipts=receipts, quote_report=quote_report, new_quote=new_quote,
                  resolver_report=resolver_report, new_resolver=new_resolver, today=today, universe_state=universe,
                  source_report=source_report, new_source=new_source)
    live = [r["branch"] for r in receipts if isinstance(r, dict) and isinstance(r.get("branch"), str)
            and r.get("state") not in rw.TERMINAL_STATES]
    candidates = view.get("candidates", {}).values() if isinstance(view, dict) else []
    open_work = {b for c in candidates if isinstance(c, dict) and c.get("status") != rw.STATUS_CLOSED
                 for b in [_branch(c)] if b}
    # Inspect the bounded cache's deterministic branches on the first pass. A remote
    # create can succeed before its receipt is saved; fresh-feed gating applies
    # to starting work, never to recovering that already existing identity.
    feed_branches = ({rw.branch_for(pam_leads.work_key(lead)) for lead in pam_state["leads"]}
                     if pam_state is not None else set())
    remote = remote_listing(gh, open_work | set(live) | feed_branches, repo_slug)
    recoverable = remote.open_branches() | {b for b in remote.branches if not remote.prs.get(b)}
    recovering = ({pam_leads.work_key(lead) for lead in pam_state["leads"]
                   if rw.branch_for(pam_leads.work_key(lead)) in recoverable}
                  if pam_state is not None and remote.complete else set())
    view = intake(queue, snap, pam_state=pam_state, receipts=receipts, new_pam=new_pam,
                  recovering_pam_keys=recovering, quote_report=quote_report, new_quote=new_quote,
                  resolver_report=resolver_report, new_resolver=new_resolver, today=today, universe_state=universe,
                  source_report=source_report, new_source=new_source)
    candidates = view.get("candidates", {}).values() if isinstance(view, dict) else []
    open_work = {b for c in candidates if isinstance(c, dict) and c.get("status") != rw.STATUS_CLOSED
                 for b in [_branch(c)] if b}
    unrecorded = remote.open_branches() - set(live)     # open remote PRs no live receipt accounts for
    prefer = unrecorded | {rw.branch_for(key) for key in recovering}
    plan = rw.plan_work(view, receipts, today, remote_complete=remote.complete, prefer=prefer,
                        source_class=source_class, skip=skip)
    reason = "; ".join(filter(None, [plan.reason, remote.reason]))
    key = plan.work.key if plan.work else ""
    if plan.action == rw.RECONCILE and closer is not None:
        state = {"queue": queue, "queue_raw": queue_raw, "doc": doc, "raw": raw, "receipts": receipts,
                 "remote": remote}
        return _close(Path(demand_dir), snap, plan, reason, state, gh=gh, today=today, repo_slug=repo_slug,
                      new_pam=new_pam, closer=closer, writes=writes, source_class=source_class, new_quote=new_quote, new_resolver=new_resolver,
                      skip=skip, universe=universe, new_source=new_source)
    if plan.action != rw.START:
        if plan.action == rw.NOOP and pam_error:
            return Outcome(rw.DEFER, pam_error)
        if plan.action == rw.NOOP and (quote_error or resolver_error or source_error):
            return Outcome(rw.NOOP, "; ".join(filter(None, [reason, quote_error, resolver_error, source_error])))
        return Outcome(plan.action, reason, key)
    stray = sorted(unrecorded - open_work)
    if stray:
        return Outcome(rw.DEFER, f"open remote work on {', '.join(stray)} matches no live receipt or open "
                                 "candidate: recover or close it before new work", key)
    if unrecorded and plan.work.branch not in unrecorded:
        return Outcome(rw.DEFER, f"open remote work on {', '.join(sorted(unrecorded))} cannot be recovered "
                                 "this run: no new work before it", key)
    if len(remote.prs.get(plan.work.branch, [])) > 1:
        return Outcome(rw.DEFER, f"duplicate remote PRs on {plan.work.branch}", key)
    receipt = _receipt(plan.work, _candidate_for(view, key), remote, today)
    if _read(path) != raw:
        return Outcome(rw.DEFER, f"{RECEIPTS_NAME} changed during the run: not overwritten", key)
    updated = {**doc, "receipts": [*receipts, receipt]}
    try:     # the queue's atomic JSON writer: temp file, fsync, os.replace — the old file survives
        research_queue.write_queue(updated, path)
    except OSError as e:
        return Outcome(rw.DEFER, f"{RECEIPTS_NAME} write failed, previous file kept: {e}", key)
    writes[RECEIPTS_NAME] = _writer_bytes(updated)
    return Outcome(rw.START, plan.reason, key, plan.work.phase, changed=True, receipts_changed=True)
