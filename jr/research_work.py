"""EspAtlas Jr — the demand work consumer's policy (SPEC-demand-work-consumer.md).

The research queue (jr/research_queue.py) records WHY a search found nothing; this module decides
what the consumer may DO about it on one run, and when a linked change actually delivered.

- `plan_work` picks at most one action per run: reconcile/resume existing work first (allowed at
  the cap), else start one new item when the daily cap and the remote listing allow it. A `new`
  candidate permits research only; authoring needs a readable primary-source validation receipt.
- A queue candidate a closure closed while that work's receipt is still live (`inconsistent_closures`)
  blocks every new start until a human settles the receipt.
- `verify_resolution` closes a candidate only on a merged, associated PR plus a same-day receipt
  of the postcondition its validation names: exactly the expected public search id set, with no
  forbidden or undeclared id (a possible sibling SKU), at a deployment containing the merge; or a
  fresh successful miner run at a revision containing it. Closure evidence carries the reservation's
  original provenance, not the queue's refreshed sliding window.

Pure functions over plain dicts, stdlib only: no network, no file writes, inputs never mutated.
The work key is an opaque hash of the normalized term plus its lifecycle opening date, so raw
search text never reaches a branch name, a command or a path.
"""
from __future__ import annotations

import copy
import dataclasses
import datetime as dt
import hashlib
import math
import re
from dataclasses import dataclass, field

import pam_leads

MAX_NEW_PER_DAY = 1           # newly started work items per UTC day (an item retried later keeps its slot)
MAX_WORK_DAYS = 2             # UTC days a live receipt without a PR may be worked (SPEC "Research window")
EXHAUSTED = "exhausted"       # _existing_action's verdict for such a receipt past its window: never a Plan action
KEY_HEX_CHARS = 16
BRANCH_PREFIX = "jr/research-"

STATUS_NEW, STATUS_VALIDATED, STATUS_LINKED, STATUS_CLOSED = "new", "validated", "linked", "closed"
STATUSES = {STATUS_NEW, STATUS_VALIDATED, STATUS_LINKED, STATUS_CLOSED}

NOOP, START, RESUME, RECONCILE, DEFER = "noop", "start", "resume", "reconcile", "defer"
PHASE_RESEARCH, PHASE_AUTHOR = "research", "author"

RECEIPT_STATES = {"reserved", "proposed", "deferred", "delivered", "rejected", "abandoned"}
TERMINAL_STATES = {"delivered", "rejected", "abandoned"}

KIND_CATALOG_SEARCH = "catalog_search"     # missing catalog content: exact public search ids
KIND_DEMAND_RESOLUTION = "demand_resolution"  # miner-resolver repair: a fresh resolved miner run
KIND_CATALOG_PART = "catalog_part"         # missing board: the exact public part endpoint serves each id
KIND_CATALOG_QUOTE = "catalog_quote"       # record hygiene: every quoted span holds on a cited page at the merge
KIND_RESOLVER_LIVE = "resolver_live"       # resolver work: boards of the vendor gained the field on main after the merge
KIND_CATALOG_SOURCE = "catalog_source"     # dead-source work: every cited url of the record answers ALIVE at the merge
COVERED_GAP = "COVERED_OK"
SOURCE_PAM = "pam_feed"
SOURCE_GSC = "gsc_query"                   # an UNRESOLVED Search Console term (jr/demand_broker.py GSC_SOURCE)
SOURCE_QUOTE = "quote_check"               # scripts/check_quotes.py's FAIL on a record of main (daily report)
SOURCE_RESOLVER = "gauge_gap"              # the data gauge's vendor × field gap (daily resolver report): CODE work, never a record
SOURCE_UNIVERSE = "board_universe"         # a registry board the catalog lacks (data/board_universe.json, jr/universe_leads.py)
SOURCE_DEAD = "source_check"               # a cited url of a record of main DEAD on two daily runs (jr/source_run.py report)

# One daily work slot PER SOURCE CLASS (decision 2026-11-08): search demand (GSC/GA4) and PAM market
# leads each start at most MAX_NEW_PER_DAY new items a day and each recover their own live item, so a
# day with new search demand still starts one feed lead. plan_work(source_class=...) narrows a pass to
# one class; without it the single shared budget of before applies (direct callers, older tests).
# The universe class has NO daily cap (owner, 2026-12-12: "no cap."): at most UNIVERSE_MAX_LIVE of its items
# are live at once. Every class shares RESEARCH_MAX_LIVE below.
CLASS_SEARCH, CLASS_PAM, CLASS_HYGIENE, CLASS_RESOLVER = "search", "pam", "hygiene", "resolver"
CLASS_UNIVERSE = "universe"
# Dead-source work (2026-12-12) is its own class, not hygiene: hygiene's slot and pass belong to the quote fixes, whose
# live item had been pending since 2026-11-28 that day; one new dead-source item a day (MAX_NEW_PER_DAY), as any class.
CLASS_DEAD_SOURCE = "dead_source"
CLASSES = {CLASS_SEARCH, CLASS_PAM, CLASS_HYGIENE, CLASS_RESOLVER, CLASS_UNIVERSE, CLASS_DEAD_SOURCE}
UNIVERSE_MAX_LIVE = 3
# Research capacity (2026-12-16): no class starts an item while this many work items without a PR are live (not
# exhausted). It is the research lane's runs a day (jr/providers.json max_runs_per_day.research; a test keeps
# them equal), and Claude is that lane's only provider: the OpenAI worker has no network by design. The daily demand
# pass (11:15Z) starts work before the day's one launch (16:20Z; ops/runner/jobs.json, a test keeps that order), so
# that launch finds at most this many items, and each gets a run on each day of its window, which burns by the
# calendar from its start. On Dec 14 six were live for three runs and three fell to a worker that could not succeed.
RESEARCH_MAX_LIVE = 3


def class_of(source) -> str:
    """The daily-slot class a work source belongs to: `pam_feed` is PAM, `quote_check` is hygiene (a
    record of main whose quoted text the cited page does not hold, 2026-11-17), everything else is search."""
    if source == SOURCE_PAM:
        return CLASS_PAM
    if source == SOURCE_RESOLVER:
        return CLASS_RESOLVER
    if source == SOURCE_UNIVERSE:
        return CLASS_UNIVERSE
    if source == SOURCE_DEAD:
        return CLASS_DEAD_SOURCE
    return CLASS_HYGIENE if source == SOURCE_QUOTE else CLASS_SEARCH


# --- the gauge_gap source (class resolver, 2026-11-17) ------------------------------------------------
# The model boundary (CLAUDE.md "North star"): an LLM solves CODE problems, never fills inventory. The
# daily resolver report ranks the gauge's gaps per vendor × field (boards of that vendor missing the
# field); each row is one work item for the executor: write the deterministic extractor for that vendor
# and field, with fixture pages and a RED test, so the hourly backfill fills every such board itself. The
# item's provenance is the row; its expected ids are the boards that should gain the field.

RESOLVER_FIELDS = ("download_mode", "usb_serial", "pinout", "dimensions_mm", "form_factor", "usb_connector",
                   "getting_started", "images")


def readable_resolver_provenance(value) -> bool:
    """A resolver report row as the broker copies it: {vendor, field, missing, records, boards, report_date}."""
    if not isinstance(value, dict):
        return False
    boards = value.get("boards")
    return (_text(value.get("vendor")) and value.get("field") in RESOLVER_FIELDS
            and isinstance(value.get("missing"), int) and not isinstance(value.get("missing"), bool) and value["missing"] > 0
            and isinstance(value.get("records"), int) and not isinstance(value.get("records"), bool) and value["records"] > 0
            and isinstance(boards, list) and boards and all(_text(b) for b in boards)
            and _date(value.get("report_date")) is not None)


def resolver_key(prov: dict) -> str:
    """`resolver-<24 hex>` of the vendor, the field and the report date: the same gap on a later report, after
    the first resolver landed, is a new lifecycle (the earlier item is closed by then); the boards never
    move the key."""
    import hashlib
    digest = hashlib.sha256(f"{prov['vendor']}\n{prov['field']}\n{prov['report_date']}".encode()).hexdigest()
    return f"resolver-{digest[:24]}"


def resolver_term(prov: dict) -> str:
    return f"resolver {prov['vendor']} {prov['field']}"


# --- the board_universe source (class universe, 2026-12-12) -------------------------------------------------
# A pioarduino registry board the catalog lacks (jr/universe_leads.py) is one BOARD item for the executor: the
# lead's fields are hints, the vendor's primary sources are the only citations. The provenance is the lead, the
# universe's date and pinned registry source, and the run date the item was listed for work, which the key
# carries (a later lifecycle of the same board is a new key, as search work's opening date is).

_UNIVERSE_PROVENANCE = {"lead", "generated", "registry", "listed_on"}
_UNIVERSE_LEAD = {"source_key", "entries", "name_hint", "chip_hint", "vendor_hint", "brand", "page", "registry_url"}
_UNIVERSE_REGISTRY = {"name", "repo", "ref", "url", "fetched"}
_UNIVERSE_ENTRY = re.compile(r"pioarduino:[A-Za-z0-9][A-Za-z0-9._+-]*")


def _hint(value, limit: int = 160) -> bool:
    return _text(value) and len(value) <= limit and not any(ord(c) < 32 for c in value)


def _http_url(value, *, https_only: bool = False) -> bool:
    schemes = ("https://",) if https_only else ("https://", "http://")
    return (isinstance(value, str) and len(value) <= 2048 and not any(c.isspace() for c in value)
            and value.startswith(schemes) and len(value) > len("https://"))


def readable_universe_provenance(value) -> bool:
    """A universe item's provenance exactly as jr/universe_leads.provenance writes it. Anything else fails closed."""
    if not isinstance(value, dict) or set(value) != _UNIVERSE_PROVENANCE:
        return False
    lead, registry = value.get("lead"), value.get("registry")
    if not (isinstance(lead, dict) and set(lead) == _UNIVERSE_LEAD
            and isinstance(registry, dict) and set(registry) == _UNIVERSE_REGISTRY):
        return False
    entries = lead.get("entries")
    return (isinstance(entries, list) and bool(entries) and all(isinstance(e, str) and _UNIVERSE_ENTRY.fullmatch(e)
                                                                  for e in entries)
            and entries == sorted(set(entries)) and lead.get("source_key") == entries[0]
            and _hint(lead.get("name_hint")) and _hint(lead.get("chip_hint")) and _hint(lead.get("vendor_hint"))
            and (lead.get("brand") is None or _hint(lead.get("brand")))
            and _http_url(lead.get("page")) and _http_url(lead.get("registry_url"), https_only=True)
            and all(_hint(registry.get(f), 2048) for f in _UNIVERSE_REGISTRY) and _date(registry.get("fetched")) is not None
            and _date(value.get("generated")) is not None and _date(value.get("listed_on")) is not None)


def universe_key(prov: dict) -> str:
    """`universe-<24 hex>` of the lead's universe key and the day it was listed for work."""
    digest = hashlib.sha256(f"{prov['lead']['source_key']}\n{prov['listed_on']}".encode()).hexdigest()
    return f"universe-{digest[:24]}"


def universe_term(prov: dict) -> str:
    return prov["lead"]["name_hint"]


def universe_provenance(state: dict, lead: dict, listed_on: str) -> dict:
    """A universe candidate's provenance: one lead of jr/universe_leads.py's state, listed for work on `listed_on`."""
    return {"lead": copy.deepcopy(lead), "generated": state["generated"], "registry": copy.deepcopy(state["registry"]),
            "listed_on": listed_on}


# --- the quote_check source (class hygiene, 2026-11-17) --------------------------------------------
# A daily `scripts/check_quotes.py --all` report on main lists the records whose quoted spans appear on
# none of their cited pages. Each such record is one work item for the executor: re-read the page and
# quote it as written, or omit the claim (cite-or-omit). Its provenance is the report row itself.

_QUOTE_FIELDS = {"record", "id", "report_date", "quotes", "urls"}


def readable_quote_provenance(value) -> bool:
    """The report row a quote work item carries: a record path under data/, its id, the report's date,
    the failing quotes (non-empty) and the record's cited urls. Anything else fails closed."""
    if not isinstance(value, dict) or set(value) != _QUOTE_FIELDS:
        return False
    record = value.get("record")
    return (_text(record) and record.startswith("data/") and record.endswith(".md") and _text(value.get("id"))
            and _date(value.get("report_date")) is not None
            and isinstance(value.get("quotes"), list) and bool(value["quotes"]) and all(_text(q) for q in value["quotes"])
            and isinstance(value.get("urls"), list) and all(_text(u) for u in value["urls"]))


def quote_key(quote: dict) -> str:
    """The work id of a quote fix: the record and the report day. The same record failing again on a later
    report is a new lifecycle; the quotes themselves never move the key."""
    digest = hashlib.sha256(f"{quote['record']}\n{quote['report_date']}".encode()).hexdigest()
    return "fix-" + digest[:24]


def quote_term(quote: dict) -> str:
    return f"quote fix {quote['id']}"


# --- the source_check source (class dead_source, 2026-12-12) ----------------------------------------------------
# The daily `jr/source_run.py` report lists, per record of main, the cited urls that answered DEAD (by
# scripts/check_sources_live.py's rule) on two consecutive daily runs. Each such record is one work item for the
# executor: replace each dead url with the current official url that shows the same thing, or omit the field and its
# citation (cite-or-omit). Its provenance is the report row itself.

_DEAD_SOURCE_FIELDS = {"record", "id", "report_date", "dead"}
_DEAD_ENTRY_FIELDS = {"field", "url", "detail"}


def readable_dead_source_provenance(value) -> bool:
    """The report row a dead-source item carries: a record path under data/, its id, the report's date and the
    record's dead entries (non-empty), each {field, url (http or https), detail}. Anything else fails closed."""
    if not isinstance(value, dict) or set(value) != _DEAD_SOURCE_FIELDS:
        return False
    record, dead = value.get("record"), value.get("dead")
    return (_text(record) and record.startswith("data/") and record.endswith(".md") and _text(value.get("id"))
            and _date(value.get("report_date")) is not None
            and isinstance(dead, list) and bool(dead)
            and all(isinstance(d, dict) and set(d) == _DEAD_ENTRY_FIELDS and _text(d.get("field"))
                    and _http_url(d.get("url")) and _text(d.get("detail")) for d in dead))


def dead_source_key(prov: dict) -> str:
    """`dead-<24 hex>` of the record and the report day: the same record listed on a later report, once its earlier
    item closed (and any hold is over), is a new lifecycle; the dead urls never move the key."""
    digest = hashlib.sha256(f"{prov['record']}\n{prov['report_date']}".encode()).hexdigest()
    return "dead-" + digest[:24]


def dead_source_term(prov: dict) -> str:
    return f"dead source {prov['id']}"


source_class = class_of


def default_verification_kind(candidate: dict) -> str:
    """The kind jr/work_record.py writes into a validation that names none: a PAM lead is a missing
    BOARD, checked at the exact part endpoint (a name hint is never an exact search); search demand
    keeps the exact public search of its term. The judge itself (verify_resolution) still reads a
    validation without a kind as catalog_search, as every validation written before 2026-11-08 was."""
    source = candidate.get("source") if isinstance(candidate, dict) else None
    if source in (SOURCE_PAM, SOURCE_UNIVERSE):       # a missing board, as a PAM lead (2026-12-12)
        return KIND_CATALOG_PART
    if source == SOURCE_RESOLVER:
        return KIND_RESOLVER_LIVE
    if source == SOURCE_DEAD:
        return KIND_CATALOG_SOURCE
    return KIND_CATALOG_QUOTE if source == SOURCE_QUOTE else KIND_CATALOG_SEARCH

_TOKEN_RE = re.compile(r"[^\W_]+")


# ═══════════════════════════ identity ═══════════════════════════

def term_key(term: str | None) -> str:
    """The research queue's dedupe key (research_queue.term_key, kept stdlib-only here)."""
    if not isinstance(term, str):
        return ""
    return " ".join(_TOKEN_RE.findall((term or "").casefold()))


def opened_on(candidate: dict) -> str | None:
    """The current lifecycle's opening date: the last reopening, else first_seen."""
    history = candidate.get("history") or []
    if not isinstance(history, list):
        return None
    reopens = [h.get("date") for h in history if isinstance(h, dict) and h.get("event") == "reopened"]
    return reopens[-1] if reopens else candidate.get("first_seen")


def work_key(term: str, opening_date: str) -> str:
    digest = hashlib.sha256(f"{term_key(term)}\n{opening_date}".encode()).hexdigest()
    return digest[:KEY_HEX_CHARS]


# Every key the broker mints, one pattern (2026-11-27): search work_key (16 hex), pam_leads.work_key (pam-),
# quote_key (fix-), resolver_key (resolver-), universe_key (universe-) and dead_source_key (dead-, both 2026-12-12). The
# operator's launcher reads it through `work_record.py launchable`, never a copy: a copy in the launcher accepted only
# the first two shapes and
# skipped the first resolver and quote items as unsafe (2026-11-27 16:20Z).
KEY_RE = re.compile(r"[0-9a-f]{16}|(?:pam|fix|resolver|universe|dead)-[0-9a-f]{24}")


def safe_key(key) -> bool:
    return isinstance(key, str) and KEY_RE.fullmatch(key) is not None


def branch_for(key: str) -> str:
    return BRANCH_PREFIX + key


def candidate_key(candidate: dict) -> str | None:
    if candidate.get("source") == SOURCE_PAM:
        feed = candidate.get("feed")
        return pam_leads.work_key(feed["lead"]) if pam_leads.readable_work_provenance(feed) else None
    if candidate.get("source") == SOURCE_QUOTE:
        quote = candidate.get("quote")
        return quote_key(quote) if readable_quote_provenance(quote) else None
    if candidate.get("source") == SOURCE_RESOLVER:
        prov = candidate.get("resolver")
        return resolver_key(prov) if readable_resolver_provenance(prov) else None
    if candidate.get("source") == SOURCE_UNIVERSE:
        prov = candidate.get("universe")
        return universe_key(prov) if readable_universe_provenance(prov) else None
    if candidate.get("source") == SOURCE_DEAD:
        prov = candidate.get("dead_source")
        return dead_source_key(prov) if readable_dead_source_provenance(prov) else None
    term, opening = candidate.get("term"), opened_on(candidate)
    return work_key(term, opening) if term_key(term) and _date(opening) else None


# ═══════════════════════════ readable inputs ═══════════════════════════

def _date(value) -> dt.date | None:
    """Only canonical YYYY-MM-DD: dates are compared and hashed as strings, so '20261105' (which
    fromisoformat also accepts) must not pass as a second spelling of '2026-11-05'."""
    try:
        parsed = dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.isoformat() == value else None


def _utc(value) -> dt.datetime | None:
    try:
        stamp = dt.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return stamp.astimezone(dt.timezone.utc) if stamp.tzinfo else None


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _links(row: dict) -> list | None:
    """linked_work refs, or None when the field is not a list (never a substring match)."""
    links = row.get("linked_work") or []
    return links if isinstance(links, list) else None


def _window(row: dict) -> dict | None:
    w = row.get("window")
    if not isinstance(w, dict):
        return None
    start, end = _date(w.get("start")), _date(w.get("end"))
    if start is None or end is None or start > end:
        return None
    return {"start": w["start"], "end": w["end"]}


def _metrics(row: dict) -> dict | None:
    """The source's own units: GSC impressions/clicks/position stay GSC metrics, GA4 counts stay
    GA4 counts. Nothing is converted or invented."""
    metrics = row.get("metrics")
    if isinstance(metrics, dict) and metrics:
        return copy.deepcopy(metrics)
    ga4 = {k: row[k] for k in ("searches", "zero_result_searches") if k in row}
    return ga4 or None


def _forbidden_ids(v: dict) -> list | None:
    """The sibling ids the validation ruled out ([] when it names none), or None when the list is
    unreadable or contradicts the expected set."""
    forbidden = v.get("forbidden_ids", [])
    if not (isinstance(forbidden, list) and all(_text(i) for i in forbidden)):
        return None
    return None if set(forbidden) & set(v["expected_ids"]) else forbidden


def readable_validation(candidate: dict) -> dict | None:
    """The identity/primary-source receipt, only when it names THIS term and is complete."""
    v = candidate.get("validation")
    if not isinstance(v, dict) or v.get("identity_verified") is not True:
        return None
    key = term_key(candidate.get("term"))
    if not key or term_key(v.get("term_key")) != key:
        return None
    sources, ids = v.get("primary_sources"), v.get("expected_ids")
    if not (_text(v.get("validated_by")) and _date(v.get("verified_on"))
            and isinstance(sources, list) and sources and all(_text(s) for s in sources)
            and isinstance(ids, list) and ids and all(_text(i) for i in ids)):
        return None
    return v if _forbidden_ids(v) is not None else None


_SNAPSHOT_CHECKS = {"source": lambda r: _text(r["source"]), "window": _window, "metrics": _metrics}


def _readable_receipt(r) -> bool:
    if not isinstance(r, dict) or not safe_key(r.get("key")):
        return False
    if not isinstance(r.get("state"), str) or r["state"] not in RECEIPT_STATES:
        return False
    if r.get("source") == SOURCE_PAM:
        if ("window" in r or "metrics" in r or not pam_leads.readable_work_provenance(r.get("feed"))
                or r["key"] != pam_leads.work_key(r["feed"]["lead"])
                or term_key(r.get("term")) != term_key(r["feed"]["lead"]["name_hint"])):
            return False
    elif r.get("source") == SOURCE_QUOTE:
        if ("window" in r or "metrics" in r or not readable_quote_provenance(r.get("quote"))
                or r["key"] != quote_key(r["quote"]) or term_key(r.get("term")) != term_key(quote_term(r["quote"]))):
            return False
    elif r.get("source") == SOURCE_RESOLVER:
        if ("window" in r or "metrics" in r or not readable_resolver_provenance(r.get("resolver"))
                or r["key"] != resolver_key(r["resolver"])
                or term_key(r.get("term")) != term_key(resolver_term(r["resolver"]))):
            return False
    elif r.get("source") == SOURCE_UNIVERSE:
        if ("window" in r or "metrics" in r or not readable_universe_provenance(r.get("universe"))
                or r["key"] != universe_key(r["universe"])
                or term_key(r.get("term")) != term_key(universe_term(r["universe"]))):
            return False
    elif r.get("source") == SOURCE_DEAD:
        if ("window" in r or "metrics" in r or not readable_dead_source_provenance(r.get("dead_source"))
                or r["key"] != dead_source_key(r["dead_source"])
                or term_key(r.get("term")) != term_key(dead_source_term(r["dead_source"]))):
            return False
    elif any(f in r and not check(r) for f, check in _SNAPSHOT_CHECKS.items()):
        return False
    if r.get("branch") != branch_for(r["key"]) or _date(r.get("started_on")) is None:
        return False
    if "last_attempt_on" in r and _date(r["last_attempt_on"]) is None:
        return False
    if "retry_on" in r and _date(r["retry_on"]) is None:
        return False
    return "pr_url" not in r or _text(r["pr_url"])


# ═══════════════════════════ plan_work ═══════════════════════════

@dataclass(frozen=True)
class Work:
    key: str
    branch: str
    term: str
    phase: str
    source: str
    window: dict | None
    metrics: dict | None
    linked_work: tuple = ()
    feed: dict = field(default_factory=dict)
    quote: dict = field(default_factory=dict)
    resolver: dict = field(default_factory=dict)
    universe: dict = field(default_factory=dict)
    dead_source: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Plan:
    action: str
    work: Work | None = None
    reason: str = ""
    exhausted: tuple = ()             # live work past its research window, not settled yet (its class pass settles it)


def _provenance(candidate: dict, own: list[dict]) -> dict:
    """The signal this work answers: the earliest receipt's snapshot when one was persisted (the
    queue refreshes window/counts daily, so the reservation's copy is the original), else the
    candidate's current fields."""
    snapshots = sorted((r for r in own if (r.get("source") in (SOURCE_PAM, SOURCE_QUOTE, SOURCE_RESOLVER, SOURCE_UNIVERSE,
                                                               SOURCE_DEAD)
                        or all(f in r for f in _SNAPSHOT_CHECKS))), key=lambda r: r["started_on"])
    row = snapshots[0] if snapshots else candidate
    if row.get("source") == SOURCE_PAM:
        return {"source": SOURCE_PAM, "window": None, "metrics": None,
                "feed": copy.deepcopy(row.get("feed"))}
    if row.get("source") == SOURCE_QUOTE:
        return {"source": SOURCE_QUOTE, "window": None, "metrics": None,
                "quote": copy.deepcopy(row.get("quote"))}
    if row.get("source") == SOURCE_RESOLVER:
        return {"source": SOURCE_RESOLVER, "window": None, "metrics": None,
                "resolver": copy.deepcopy(row.get("resolver"))}
    if row.get("source") == SOURCE_UNIVERSE:
        return {"source": SOURCE_UNIVERSE, "window": None, "metrics": None,
                "universe": copy.deepcopy(row.get("universe"))}
    if row.get("source") == SOURCE_DEAD:
        return {"source": SOURCE_DEAD, "window": None, "metrics": None,
                "dead_source": copy.deepcopy(row.get("dead_source"))}
    return {"source": row.get("source"), "window": _window(row), "metrics": _metrics(row)}


def _work(candidate: dict, receipts: list[dict]) -> Work | None:
    """The work item for a candidate's current lifecycle, or None when its provenance is not
    readable (no source, window, metrics, opening date or linked_work list): it fails closed."""
    term, opening, links = candidate.get("term"), opened_on(candidate), _links(candidate)
    if not (term_key(term) and _date(opening) and links is not None):
        return None
    key = candidate_key(candidate)
    if key is None:
        return None
    own = [r for r in receipts if r["key"] == key]
    prov = _provenance(candidate, own)
    if prov["source"] == SOURCE_PAM:
        if ("window" in candidate or "metrics" in candidate
                or not pam_leads.readable_work_provenance(prov["feed"])
                or key != pam_leads.work_key(prov["feed"]["lead"])
                or term_key(term) != term_key(prov["feed"]["lead"]["name_hint"])):
            return None
    elif prov["source"] == SOURCE_QUOTE:
        if ("window" in candidate or "metrics" in candidate or not readable_quote_provenance(prov["quote"])
                or key != quote_key(prov["quote"]) or term_key(term) != term_key(quote_term(prov["quote"]))):
            return None
    elif prov["source"] == SOURCE_RESOLVER:
        if ("window" in candidate or "metrics" in candidate or not readable_resolver_provenance(prov["resolver"])
                or key != resolver_key(prov["resolver"]) or term_key(term) != term_key(resolver_term(prov["resolver"]))):
            return None
    elif prov["source"] == SOURCE_UNIVERSE:
        if ("window" in candidate or "metrics" in candidate or not readable_universe_provenance(prov["universe"])
                or key != universe_key(prov["universe"]) or term_key(term) != term_key(universe_term(prov["universe"]))):
            return None
    elif prov["source"] == SOURCE_DEAD:
        if ("window" in candidate or "metrics" in candidate or not readable_dead_source_provenance(prov["dead_source"])
                or key != dead_source_key(prov["dead_source"])
                or term_key(term) != term_key(dead_source_term(prov["dead_source"]))):
            return None
    elif not (_text(prov["source"]) and prov["window"] and prov["metrics"]):
        return None
    refs = [ref for ref in links if _text(ref)] + [r["pr_url"] for r in own if "pr_url" in r]
    phase = PHASE_AUTHOR if (candidate.get("status") in (STATUS_VALIDATED, STATUS_LINKED)
                             and readable_validation(candidate)) else PHASE_RESEARCH
    return Work(key=key, branch=branch_for(key), term=term, phase=phase, linked_work=tuple(dict.fromkeys(refs)),
                **prov)


def exhausted(receipt: dict, today: str) -> bool:
    """A live receipt without a PR whose research window is over: MAX_WORK_DAYS UTC days from its
    `retry_on` (a human re-armed it) else its `started_on`. Computed from fields main always holds:
    attempt stamps live on the work branch and reach main only with a PR."""
    if receipt.get("state") in TERMINAL_STATES or "pr_url" in receipt:
        return False
    start, day = _date(receipt.get("retry_on") or receipt.get("started_on")), _date(today)
    return start is not None and day is not None and (day - start).days >= MAX_WORK_DAYS


def launch_state(receipt: dict, today: str) -> str:
    """The operator launcher's one rule for a receipt (main's or a work branch's): `busy` (terminal,
    a PR exists, or already attempted today), `exhausted` (past its research window) or `free`."""
    if (receipt.get("state") in TERMINAL_STATES or "pr_url" in receipt
            or receipt.get("last_attempt_on") == today):
        return "busy"
    return EXHAUSTED if exhausted(receipt, today) else "free"


def _existing_action(candidate: dict, own: list[dict], today: str) -> str | None:
    """reconcile / resume for a candidate that already has work this lifecycle, EXHAUSTED for work
    past its research window, else None."""
    if candidate.get("status") == STATUS_LINKED or _links(candidate):
        return RECONCILE                            # existing controller work is reconciled, never duplicated
    live = [r for r in own if r["state"] not in TERMINAL_STATES]
    if not live:
        return None
    if any("pr_url" in r for r in own):
        return RECONCILE
    if all(exhausted(r, today) for r in live):
        return EXHAUSTED                            # never resumed; no longer holds its class
    last = max(r.get("last_attempt_on") or r["started_on"] for r in live)
    return RECONCILE if last >= today else RESUME   # one attempt per day; a later day retries


def _open_candidates(queue) -> list[dict] | None:
    rows = queue.get("candidates") if isinstance(queue, dict) else None
    if not isinstance(rows, dict) or not all(isinstance(c, dict) for c in rows.values()):
        return None
    return sorted(rows.values(), key=lambda c: (term_key(c.get("term")), str(c.get("term"))))


def _closure_work(candidate: dict) -> str | None:
    """The work id a broker closure recorded on a closed candidate (its last history entry), else None.
    A candidate closed by hand records no such entry."""
    history = candidate.get("history")
    last = history[-1] if isinstance(history, list) and history else None
    if candidate.get("status") != STATUS_CLOSED or not isinstance(last, dict) or last.get("event") != "closed":
        return None
    return last["work"] if _text(last.get("work")) else None


def inconsistent_closures(queue, receipts) -> list[str]:
    """Work ids a closure closed in the queue while a receipt for that work is still live: the
    receipts write and the queue restore both failed, or a foreign queue write won the race.
    Sorted; [] when the queue is unreadable (plan_work refuses that on its own)."""
    rows = _open_candidates(queue)
    if rows is None:
        return []
    closed = {_closure_work(c) for c in rows} - {None}
    live = {r.get("key") for r in receipts or [] if isinstance(r, dict) and r.get("state") not in TERMINAL_STATES}
    return sorted(closed & live)


def one_sided_closures(queue, receipts, base_receipts=()) -> list[str]:
    """Work ids whose closure the pair records on one side only, in either direction: a receipt a
    closure settled (it carries the closure's `resolution`) with no closed event for that work in the
    queue's history, or a closed candidate whose receipt — in `receipts` or the `base_receipts` it
    was settled from — is absent or still live. A closure that had no receipt to settle needs none.
    Sorted; [] when the queue is unreadable (plan_work refuses that on its own)."""
    rows = _open_candidates(queue)
    if rows is None:
        return []
    rows_of = [r for r in receipts or [] if isinstance(r, dict)]
    recorded = {h.get("work") for c in rows for h in c.get("history") or []
                if isinstance(h, dict) and h.get("event") == "closed"}
    settled = {r.get("key") for r in rows_of
               if r.get("state") in TERMINAL_STATES and isinstance(r.get("resolution"), dict)}
    present = {r.get("key") for r in rows_of}
    live = {r.get("key") for r in rows_of if r.get("state") not in TERMINAL_STATES}
    had = {r.get("key") for r in base_receipts or [] if isinstance(r, dict)}
    closed = {_closure_work(c) for c in rows} - {None}
    return sorted((settled - recorded) | (closed & (live | (had - present))))


def plan_work(queue: dict, receipts: list[dict], today: str, *, remote_complete: bool = False,
              prefer: set | frozenset = frozenset(), source_class: str | None = None,
              skip: set | frozenset = frozenset()) -> Plan:
    """The one action this run may take. `receipts` are the consumer's persisted work receipts;
    `remote_complete` says the deterministic branches and PRs/issues in all states were listed
    completely. An uncertain listing permits nothing: no blind create, no resumed execution.
    `prefer` names branches whose remote work exists unrecorded: such work starts first, so it is
    recovered before any other new work takes the day's slot. `source_class` (CLASS_SEARCH or
    CLASS_PAM) narrows the pass to one daily-slot class: only that class's live work is recovered or
    reconciled, only its candidates may start, and the daily cap counts that class's starts; the
    fail-closed checks over the whole pair (unreadable receipts, unknown statuses, orphans,
    inconsistent closures) still block every class. None keeps the single shared budget. `skip` names live
    work this run already reconciled and found PENDING (or resumed: the universe pass, 2026-12-12): it stays live
    and held, but is not planned again, so the next live item of the class is reconciled (the resolver pass,
    2026-12-05). CLASS_UNIVERSE has no daily cap; it starts nothing while UNIVERSE_MAX_LIVE of its items are live."""
    if source_class is not None and source_class not in CLASSES:
        raise ValueError(f"unknown work source class {source_class!r}: one of {sorted(CLASSES)}")
    if _date(today) is None:
        return Plan(DEFER, reason=f"unreadable run date {today!r}")
    if not remote_complete:
        return Plan(DEFER, reason="remote work listing incomplete or unreadable: no create or resume")
    receipts = list(receipts or [])
    if not all(_readable_receipt(r) for r in receipts):
        return Plan(DEFER, reason="corrupt work receipt: fail closed")
    rows = _open_candidates(queue)
    if rows is None:
        return Plan(DEFER, reason="unreadable research queue")

    blocked = [f"inconsistent closure of work {k}: the queue closed it but its receipt is still live; "
               "settle that receipt before new work"
               for k in inconsistent_closures(queue, receipts)]
    startable, settled_keys, open_keys = [], set(), set()
    for c in rows:
        if not isinstance(c.get("status"), str) or c["status"] not in STATUSES:
            blocked.append(f"{c.get('term')!r}: unknown status {c.get('status')!r}")
            continue
        work = _work(c, receipts)
        if c["status"] == STATUS_CLOSED:
            if work:
                settled_keys.add(work.key)
            continue
        if work is None:
            blocked.append(f"{c.get('term')!r}: missing provenance (source/window/metrics/date)")
            continue
        open_keys.add(work.key)
        own = [r for r in receipts if r["key"] == work.key]
        if len({r["pr_url"] for r in own if "pr_url" in r}) > 1:
            blocked.append(f"{work.term!r}: duplicate remote PRs for work {work.key}")
            continue
        in_class = source_class is None or class_of(work.source) == source_class
        action = _existing_action(c, own, today)
        if action == EXHAUSTED:
            continue                           # neither resumed nor startable; _naming reports it
        if action in (RECONCILE, RESUME) and work.key in skip:
            continue                           # reconciled (or resumed) this run, still pending: held, never re-planned
        if action and in_class:
            return _naming(Plan(action, work, reason=f"existing work {work.key}"), rows, receipts, today,
                           source_class)
        if not action and not own and in_class:
            startable.append((c, work))        # another class's live work is that class's pass to recover

    orphans = {r["key"] for r in receipts if r["state"] not in TERMINAL_STATES} - open_keys - settled_keys
    def named(plan: Plan) -> Plan:
        return _naming(plan, rows, receipts, today, source_class)

    if blocked or orphans:
        detail = blocked + [f"outstanding work {k} matches no open candidate" for k in sorted(orphans)]
        return named(Plan(DEFER, reason="; ".join(detail)))
    if not startable:
        return named(Plan(NOOP, reason="no open candidate needs work"))
    if source_class == CLASS_UNIVERSE:         # no daily cap (owner, 2026-12-12): a bound on live items instead
        live = {r["key"] for r in receipts if r["state"] not in TERMINAL_STATES
                and class_of(r.get("source")) == CLASS_UNIVERSE}
        if len(live) >= UNIVERSE_MAX_LIVE:
            return named(Plan(DEFER, reason=f"live cap of {UNIVERSE_MAX_LIVE} universe work item(s) reached"))
    else:
        started = {r["key"] for r in receipts if r["started_on"] == today
                   and (source_class is None or class_of(r.get("source")) == source_class)}
        if len(started) >= MAX_NEW_PER_DAY:
            which = f" {source_class}" if source_class else ""
            return named(Plan(DEFER, reason=f"daily cap of {MAX_NEW_PER_DAY} new{which} work item(s) reached"))
    taken = {r["key"] for r in receipts if r["state"] not in TERMINAL_STATES and "pr_url" not in r
             and not exhausted(r, today)}
    if len(taken) >= RESEARCH_MAX_LIVE:
        return named(Plan(DEFER, reason=f"research capacity: {len(taken)} live work item(s) hold the "
                                        f"{RESEARCH_MAX_LIVE} research runs a day (jr/providers.json)"))
    startable.sort(key=lambda cw: (cw[1].branch not in prefer, cw[1].source == SOURCE_PAM,
                                  cw[1].phase != PHASE_AUTHOR,  # search demand before market leads
                                  -_resolver_missing(cw[0]),    # resolver gaps: most boards missing first
                                  _gsc_rank(cw[0]),             # search demand: GSC by impressions, then site search
                                  _universe_unbranded(cw[0])))  # universe leads: a catalog brand's first
    return named(Plan(START, startable[0][1], reason="new work"))


def _resolver_missing(candidate: dict) -> int:
    """The boards a resolver gap is missing (the report's own rank, SPEC-demand-work-consumer "Resolver work"),
    0 for any other source. Without it the class started gaps in term order: on 2026-12-10 "resolver adafruit
    form_factor" (3 boards, row 39) went before "resolver adafruit pinout" (26 boards, row 0)."""
    prov = candidate.get("resolver") if candidate.get("source") == SOURCE_RESOLVER else None
    missing = prov.get("missing") if isinstance(prov, dict) else None
    return missing if isinstance(missing, int) and not isinstance(missing, bool) else 0


def _gsc_rank(candidate: dict) -> tuple[bool, int | float]:
    """The search class's start order (SPEC-demand-work-consumer "Selection"): GSC items first, most impressions (their
    `metrics`, GSC's own units) first; a GA4 site-search item after every GSC item; any other source (False, 0).
    A missing, non-numeric, boolean or non-finite impressions value ranks as 0 and never raises. Without it the class
    started items in term order: on 2026-12-14 "esp 32 s31" (12 impressions) went before "esp32 firmware list" (28),
    and "esp32 groovebox" waited 12 snapshots behind names earlier in the alphabet."""
    source = candidate.get("source")
    site_search = source != SOURCE_GSC and class_of(source) == CLASS_SEARCH
    metrics = candidate.get("metrics") if source == SOURCE_GSC else None
    value = metrics.get("impressions") if isinstance(metrics, dict) else None
    ok = (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, float) and math.isfinite(value))
    return site_search, -value if ok else 0


def _universe_unbranded(candidate: dict) -> bool:
    """A universe lead whose vendor names no catalog brand (SPEC "Universe work", order); False for any other
    source. With the queue's term order behind it, the plan starts leads in jr/universe_leads.py's order."""
    prov = candidate.get("universe") if candidate.get("source") == SOURCE_UNIVERSE else None
    lead = prov.get("lead") if isinstance(prov, dict) else None
    return isinstance(lead, dict) and lead.get("brand") is None


def _naming(plan: Plan, rows: list[dict], receipts: list[dict], today: str, source_class: str | None) -> Plan:
    """`plan` carrying every exhausted work item of its class in `exhausted` and in its reason, so every broker
    pass reports what is not settled yet: each class's pass settles it `abandoned` itself when the remote holds no
    work for it (SPEC "Every class settles its own exhausted work", 2026-12-12); one it names was not settled."""
    keys = set()
    for c in rows:
        status = c.get("status")
        work = (_work(c, receipts) if isinstance(status, str) and status in STATUSES and status != STATUS_CLOSED
                else None)
        if work and (source_class is None or class_of(work.source) == source_class):
            own = [r for r in receipts if r["key"] == work.key]
            if _existing_action(c, own, today) == EXHAUSTED:
                keys.add(work.key)
    if not keys:
        return plan
    note = (f"exhausted after {MAX_WORK_DAYS} days without a PR, settled abandoned by its class pass when the "
            "remote holds no work for it: " + ", ".join(sorted(keys)))
    return dataclasses.replace(plan, exhausted=tuple(sorted(keys)),
                               reason="; ".join(filter(None, [plan.reason, note])))


# ═══════════════════════════ verify_resolution ═══════════════════════════

@dataclass(frozen=True)
class Resolution:
    status: str                       # delivered | rejected | pending
    reason: str
    closed_on: str | None = None
    evidence: dict = field(default_factory=dict)


def _pending(reason: str) -> Resolution:
    return Resolution("pending", reason)


def _merge_problem(candidate: dict, pr: dict) -> Resolution | None:
    if not isinstance(pr, dict) or not _text(pr.get("url")) or pr["url"] not in (_links(candidate) or []):
        return _pending("PR is not linked to this candidate")
    if pr.get("merged") is True:
        if _text(pr.get("merge_sha")) and _utc(pr.get("merged_at")):
            return None
        return _pending("merged PR has no readable merge SHA/time")
    if pr.get("state") == "closed" and pr.get("merged") is False:
        return Resolution("rejected", pr.get("rejection_reason") or "PR closed without merging")
    return _pending("PR not merged")


def _receipt_problem(receipt: dict, candidate: dict, pr: dict, kind: str, today: str) -> str | None:
    """Shared freshness/association rules: same kind, same query, the same merge, observed
    after the merge on today's UTC day."""
    if receipt.get("kind", KIND_CATALOG_SEARCH) != kind:
        return f"receipt is not a {kind} verification"
    if not _text(receipt.get("query")) or term_key(receipt["query"]) != term_key(candidate.get("term")):
        return "receipt checks a different query"
    if receipt.get("merge_sha") != pr["merge_sha"] or receipt.get("contains_merge") is not True:
        return "receipt does not observe a revision containing this merge"
    checked = _utc(receipt.get("checked_at"))
    if checked is None or checked < _utc(pr["merged_at"]):
        return "receipt predates the merge or has no readable time"
    if checked.date().isoformat() != today:
        return "receipt was not observed today"
    return None


def _catalog_search_problem(receipt: dict, expected: list, forbidden: list) -> str | None:
    """Exact-SKU: the response is exactly the declared expected set, order irrelevant. A missing
    id (a partial positive) stays open; so does any extra id, forbidden or merely undeclared — it
    may be a sibling the validation never named. Unreadable ids stay open, never raise."""
    if receipt.get("http") != 200 or not _text(receipt.get("deployment")):
        return "live search not successful at a known deployment"
    ids = receipt.get("ids")
    if not (isinstance(ids, list) and all(_text(i) for i in ids)):
        return "live search ids unreadable"
    missing = [i for i in expected if i not in ids]
    if missing:
        return f"live search lacks expected ids {missing}"
    siblings = [i for i in forbidden if i in ids]
    if siblings:
        return f"live search also returns forbidden sibling ids {siblings}"
    extra = sorted(set(ids) - set(expected))
    return f"live search also returns undeclared ids {extra}" if extra else None


def _demand_resolution_problem(receipt: dict, expected: list, forbidden: list) -> str | None:
    if receipt.get("exit_code") != 0 or not _text(receipt.get("mined_revision")):
        return "no successful miner run at a known revision"
    resolved = receipt.get("resolved") if isinstance(receipt.get("resolved"), dict) else {}
    if resolved.get("board") not in expected:   # expected and forbidden are disjoint
        return f"miner resolved {resolved.get('board')!r}, not {expected}"
    if receipt.get("gap") != COVERED_GAP:
        return f"miner gap is {receipt.get('gap')!r}, not {COVERED_GAP}"
    return None


def _catalog_part_problem(receipt: dict, expected: list, forbidden: list) -> str | None:
    """Exact parts: every expected id is served by the public part endpoint (and listed by a search
    for that very id) at the deployment, and no forbidden sibling is. A missing id stays open; a
    forbidden one present stays open. Unreadable lists stay open, never raise."""
    if receipt.get("http") != 200 or not _text(receipt.get("deployment")):
        return "live part reads not successful at a known deployment"
    lists = {f: receipt.get(f) for f in ("ids", "missing", "forbidden_hits")}
    for name, value in lists.items():
        if not (isinstance(value, list) and all(_text(i) for i in value)):
            return f"live part {name} unreadable"
    absent = [i for i in expected if i not in lists["ids"] or i in lists["missing"]]
    if absent:
        return f"live catalog lacks expected parts {absent}"
    siblings = [i for i in forbidden if i in lists["forbidden_hits"] or i in lists["ids"]]
    if siblings:
        return f"live catalog also serves forbidden sibling parts {siblings}"
    return None


def _catalog_quote_problem(receipt: dict, expected: list, forbidden: list) -> str | None:
    """Record hygiene: at the merge, scripts/check_quotes.py finds every quoted span of the record on a
    cited page (PASS). FAIL or INCONCLUSIVE stay open; the record must be one the validation expected."""
    if receipt.get("verdict") != "PASS":
        return f"quotes {receipt.get('verdict')!r} at the merge, not PASS"
    if not _text(receipt.get("record")) or receipt.get("id") not in expected:
        return f"the checked record {receipt.get('id')!r} is not the expected {expected}"
    return None


def _resolver_live_problem(receipt: dict, expected: list, forbidden: list) -> str | None:
    """Resolver work: after the merge, the hourly backfill (deterministic code, never the delegate) wrote
    the field on boards of the vendor. Delivered when at least min(3, len(expected)) of the expected boards
    now carry the field on main; fewer stays open (the next delegate run gets the backfill log)."""
    gained = receipt.get("gained")
    if not isinstance(gained, list) or not all(_text(b) for b in gained):
        return "gained is not a list of board ids"
    stray = sorted(set(gained) - set(expected))
    if stray:
        return f"gained boards outside the expected set: {', '.join(stray)}"
    need = min(3, len(expected))
    if receipt.get("verdict") != "PASS" or len(set(gained)) < need:
        return f"{len(set(gained))} of {len(expected)} expected boards gained {receipt.get('field')!r} (need {need})"
    return None


def _catalog_source_problem(receipt: dict, expected: list, forbidden: list) -> str | None:
    """Dead-source work: at the merge, every sources[].url of the record answers ALIVE by
    scripts/check_sources_live.status_verdict (PASS). A DEAD url (FAIL) or one that did not answer (INCONCLUSIVE)
    stays open and is named; the record must be the one the validation expected."""
    if receipt.get("verdict") != "PASS":
        urls = receipt.get("urls") if isinstance(receipt.get("urls"), list) else []
        named = [f"{u.get('url')} ({u.get('detail')})" for u in urls
                 if isinstance(u, dict) and u.get("status") != "ALIVE"]
        return f"sources {receipt.get('verdict')!r} at the merge, not PASS: {', '.join(named) or 'no urls read'}"
    if not _text(receipt.get("record")) or receipt.get("id") not in expected:
        return f"the checked record {receipt.get('id')!r} is not the expected {expected}"
    return None


_KIND_CHECKS = {KIND_CATALOG_SEARCH: (_catalog_search_problem, ("http", "deployment", "ids")),
                KIND_CATALOG_QUOTE: (_catalog_quote_problem, ("record", "merge_sha", "verdict")),
                KIND_RESOLVER_LIVE: (_resolver_live_problem, ("vendor", "field", "merge_sha", "gained", "verdict")),
                KIND_CATALOG_SOURCE: (_catalog_source_problem, ("record", "merge_sha", "verdict", "urls")),
                KIND_DEMAND_RESOLUTION: (_demand_resolution_problem,
                                         ("mined_revision", "exit_code", "resolved", "gap")),
                KIND_CATALOG_PART: (_catalog_part_problem,
                                    ("http", "deployment", "ids", "missing", "forbidden_hits"))}


def verify_resolution(candidate: dict, pr: dict, observed_receipt: dict, today: str, *,
                      work_receipts: list[dict] | None = None) -> Resolution:
    """delivered (closed_on=today, with evidence) only for the linked, merged PR plus a same-day
    receipt of the postcondition the validation's verification kind names; rejected for a PR
    closed unmerged; pending for everything else, including any unreadable input. The evidence's
    source/window/metrics come from this work's reservation in `work_receipts` (the consumer's
    persisted receipts) when one was snapshotted, else from the candidate."""
    if not isinstance(candidate, dict) or candidate.get("status") != STATUS_LINKED or _date(today) is None:
        return _pending("candidate is not linked work or the run date is unreadable")
    validation = readable_validation(candidate)
    if validation is None:
        return _pending("no readable identity validation")
    merge = _merge_problem(candidate, pr)
    if merge:
        return merge
    kind = validation.get("verification_kind", KIND_CATALOG_SEARCH)
    if not isinstance(kind, str) or kind not in _KIND_CHECKS:
        return _pending(f"unknown verification kind {kind!r}")
    if not isinstance(observed_receipt, dict):
        return _pending("no readable verification receipt")
    check, fields = _KIND_CHECKS[kind]
    forbidden = _forbidden_ids(validation)
    problem = (_receipt_problem(observed_receipt, candidate, pr, kind, today)
               or check(observed_receipt, validation["expected_ids"], forbidden))
    if problem:
        return _pending(problem)
    receipts = list(work_receipts or [])
    if not all(_readable_receipt(r) for r in receipts):
        return _pending("corrupt work receipt: fail closed")
    work = _work(candidate, receipts)
    if work is None:
        return _pending("unreadable provenance (source/window/metrics/date)")
    evidence = {"pr_url": pr["url"], "merge_sha": pr["merge_sha"], "merged_at": pr["merged_at"],
                "verification_kind": kind, "query": observed_receipt["query"],
                "checked_at": observed_receipt["checked_at"],
                "expected_ids": list(validation["expected_ids"]), "forbidden_ids": list(forbidden),
                "source": work.source}
    if work.source == SOURCE_PAM:
        evidence["feed"] = copy.deepcopy(work.feed)
    elif work.source == SOURCE_UNIVERSE:
        evidence["universe"] = copy.deepcopy(work.universe)
    elif work.window is not None:      # resolver and quote work carry no GSC window (dict(None) raised, 2026-12-05)
        evidence.update(window=dict(work.window), metrics=work.metrics)
    evidence.update({f: copy.deepcopy(observed_receipt[f]) for f in fields})
    return Resolution("delivered", f"{kind} postcondition observed", closed_on=today, evidence=evidence)
