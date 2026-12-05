"""EspAtlas Jr — read-only demand miner (SPEC-jr-demand-driven.md §3, Phase 1 — §12).

Pulls GSC query-gap demand (D1 `[query]`, D4 `[query,page]`) and attempts GA4 on-site
search (D2 `eventName` × `customEvent:q`) via **Composio** — reusing `telemetry.py`'s exact auth pattern
(same `KEY`/`ENTITY`/`GA4_PROPERTY`/`GSC_SITE`, same `_ex()` executor; not forked here, see
`_pull_live()`). Normalizes, floor-filters, dedups/merges, weights (a pure versioned
formula), resolves each term to a catalog entity by REUSING `scorer.py`'s `device_map` /
`capability_map` (zero LLM, no new guessing — SPEC §4) plus a deterministic chip/part id match
against the atlas's real socs/modules (`tools.board_refs()` — same ground truth `index.json`'s
`/parts/<id>` pages are built from, no hardcoded chip list), and classifies the gap against the
current atlas (`data/firmware/`, `data/recipes/` — the same ground truth `tools.py` already
reads) into one of UNCOVERED / RANKS_POORLY / COVERED_OK / UNRESOLVED.

**READ-ONLY.** This module never authors a record, opens a PR, or touches `main`. It writes
a git-tracked snapshot (`docs/demand/<date>.json`), the zero-result research queue
(`docs/demand/research-queue.json`, SPEC-demand-research-queue.md) and a Telegram digest —
that's it. See SPEC §12 Phase 1.

The only network-touching function is `_pull_live()` — every other function in this module
is a pure function over plain dicts/lists, so `test_demand.py` runs entirely offline.

Run with the composio venv:  ~/.composio-venv/bin/python demand.py [--telegram]
(the Telegram digest is opt-in; the daily runner, jr/demand_run.py, leaves it off)
"""
from __future__ import annotations
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import notify  # stdlib-only
import telemetry  # import is side-effect free (composio loads lazily); only the floor is read here
import tools
import analytics_cross  # reuses fetch_trends() verbatim (SPEC-analytics-cross.md §7) — not forked here
import demand_signal  # is_dated_snapshot: the one rule for which docs/demand/*.json is a snapshot
import research_queue  # the zero-result research lane (SPEC-demand-research-queue.md)
import lane_yield as ly  # the ② ledger copies the demand lane's yield row (docs/DARK-FACTORY.md)
from capability_map import capabilities_from_text
from device_map import device_from_text

JR_DIR = Path(__file__).resolve().parent
REPO = JR_DIR.parent
DEMAND_DIR = REPO / "docs" / "demand"

# ─────────────────────────── versioned constants (SPEC §3) ───────────────────────────
WEIGHT_FORMULA_VERSION = "v2"           # v2: + Google Trends additive boost (see apply_trends_boost)
WINDOW_DAYS = 28                        # §3.1 / ⟨Q6⟩ — wider than the digest's 7d, beats k-anonymity
MIN_IMPRESSIONS = telemetry.MIN_IMPRESSIONS  # D1/D4 floor (§3.3) — one value, shared with the weekly digest
MIN_EVENTS = 5                          # D2/D3 floor
FIRST_PARTY_WEIGHT_MULTIPLIER = 2.0     # D2/D3 = purest intent, weighted above D1/D4 (§3.6)
ZERO_RESULT_MULTIPLIER = 1.5            # a first-party search that returned NOTHING is the strongest signal
TRENDS_BOOST_MAX = 0.5                  # v2: Trends interest=100 -> +50% weight; interest=0/absent -> +0% (long-tail safe)

# D2 = GA4 site-search events the site sends with param `q` (apps/web/lib/use-explorer.ts)
GA4_SEARCH_SUBMIT = "search_submit"
GA4_SEARCH_EMPTY = "search_empty"
GA4_SITE_SEARCH_EVENTS = (GA4_SEARCH_SUBMIT, GA4_SEARCH_EMPTY)
SOURCE_SHORT = {"gsc_query": "gsc", "ga4_sitesearch": "ga4"}      # ② ledger names (docs/DARK-FACTORY.md)
DEMAND_LANE = "demand"                                            # the lane-yield.jsonl lane that works demand items
GA4_RESEARCH_SOURCE = f"ga4 {GA4_SEARCH_EMPTY}"   # the research queue's provenance for these counts
GA4_PLACEHOLDER_TERMS = {"(not set)", "(other)"}  # no `q` sent / high-cardinality rollup — never a typed term

# RANKS_POORLY thresholds (§4) — "high-impression + low-CTR + weak-position" made concrete
RANKS_POORLY_MIN_IMPRESSIONS = 50
RANKS_POORLY_MAX_CTR = 0.02
RANKS_POORLY_MIN_POSITION = 15.0

GAP_UNCOVERED = "UNCOVERED"
GAP_RANKS_POORLY = "RANKS_POORLY"
GAP_COVERED_OK = "COVERED_OK"
GAP_UNRESOLVED = "UNRESOLVED"

# generic words that are never themselves a firmware identity — excluded from firmware-token
# matching so e.g. "esp32" doesn't false-match every catalogued id that happens to start with it
_STOPWORDS = {"esp32", "esp", "firmware", "board", "device", "for", "the", "and", "on", "with", "a"}
_WS_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-z0-9]+")


# ═══════════════════════════ normalize / tokenize ═══════════════════════════

def normalize_term(text: str | None) -> str:
    """Lowercase, strip, collapse whitespace — the one normalization every term goes through
    before anything else (§3.4). Device-alias canonicalization happens implicitly via
    `resolve_entity()` + entity-keyed dedup (§4), not by rewriting the text here."""
    return _WS_RE.sub(" ", (text or "").strip().lower())


def _words(term: str) -> list[str]:
    """Deduped tokens of a normalized term, in first-seen order (deterministic matching)."""
    return list(dict.fromkeys(_TOKEN_RE.findall(term)))


# ═══════════════════════════ entity resolution (SPEC §4) ═══════════════════════════

def _firmware_id_parts(fid: str) -> list[str]:
    return [p for p in re.split(r"[-_]", fid) if len(p) >= 4]


def _firmware_token_match(words: list[str], firmware_ids: set[str]) -> str | None:
    """First word (>=4 chars, not a stopword) that identifies a catalogued firmware id, tried in
    two tiers per id: (1) EXACT match against one of the id's `-`/`_`-separated parts (>=4
    chars) — e.g. word 'nemo' == a part of 'm5stick-nemo'. (2) substring match against the
    WHOLE id, but ONLY when that id has no separator to split on at all (e.g. word 'marauder'
    in the fused id 'esp32marauder', which can't be tokenized any finer). Tier 2 deliberately
    does NOT apply to hyphenated ids: without it, a generic board-name fragment like 'stick'
    (part of the word 'm5stick' but not equal to it) would substring-match 'm5stick-nemo' and
    misresolve an unrelated board query (e.g. 'm5 stick s3') to the nemo firmware — a real
    false positive caught running this miner live against esp-atlas.com's actual GSC data.
    Matches ONLY against ALREADY-catalogued ids: this is a parser over the existing atlas,
    never a guess at a firmware that doesn't exist yet (that's exactly why a genuinely-new
    firmware name can only ever land in UNRESOLVED in Phase 1 — see classify_gap's docstring)."""
    ids_sorted = sorted(firmware_ids)
    for word in words:
        if len(word) < 4 or word in _STOPWORDS:
            continue
        for fid in ids_sorted:
            if word in _firmware_id_parts(fid):
                return fid
            if "-" not in fid and "_" not in fid and word in fid:
                return fid
    return None


def _chip_from_term(term: str) -> str | None:
    """A specific ESP32 chip-family token named in the term (e.g. 'esp32-c6'), reusing the same
    regex the scorer already trusts (`tools._page_chip_families`). A bare 'esp32' mention with
    no specific variant present is still reported (generic chip interest), lowest priority."""
    families = tools._page_chip_families(term)
    if not families:
        return None
    specific = families - {"esp32"}
    if specific:
        return sorted(specific)[0]
    return "esp32" if "esp32" in families else None


# a SHAPE match (any esp32-<letter><1-2 digits> variant), not a hardcoded chip list — this is
# what lets a real-but-not-yet-catalogued chip (e.g. a future esp32-c9) still resolve to a
# candidate part id and classify structurally as UNCOVERED, rather than falling through to
# UNRESOLVED just because it isn't in the catalog yet (§4's part/chip fix). The optional
# `[\s-]?` separator is what makes 'esp32 c6' and 'esp32-c6' canonicalize to the same id.
_CHIP_VARIANT_RE = re.compile(r"esp32[\s-]?([a-z]\d{1,2})\b")


def _chip_part_candidate(term: str) -> str | None:
    """A candidate 'esp32-<variant>' PART id parsed out of the term by shape, e.g. both
    'esp32-c6' and 'esp32 c6' -> 'esp32-c6'. Existence in the atlas is NOT checked here (that's
    classify_gap's job, against the live `part_ids` catalog) — same division of labor as
    `firmware_token` above."""
    m = _CHIP_VARIANT_RE.search(term)
    return f"esp32-{m.group(1)}" if m else None


def resolve_entity(term: str, firmware_ids: set[str], catalog: list[dict] | None = None) -> dict:
    """Term -> entity candidates, PARSING ONLY via the scorer's existing maps (§4.1): no new
    intelligence, no LLM. `board` via `device_map.device_from_text` (only ever a catalogued
    board id, by construction); failing that, and only for a term with no `firmware_token` and
    no `part` (their behaviour stays exactly as without a catalog), via the research queue's
    vendor-prefix model-key rule against `catalog` (`research_queue.model_board`: a model number
    like 'fnk0104s' held by exactly one board record), with that key kept as `board_model`.
    `chip` from the board's ground-truth soc if a board matched, else any specific chip family
    named directly in the term. `firmware_token` via substring match against catalogued
    firmware ids. `part` via `_chip_part_candidate` — a SHAPE-matched
    esp32-<variant> chip/part id (§4's part/chip fix; existence checked later by classify_gap
    against the live catalog, never here). `capability` via `capability_map`'s controlled
    vocabulary. Any of these may be None/[] — the caller decides what that means (classify_gap)."""
    firmware_token = _firmware_token_match(_words(term), firmware_ids)
    part = _chip_part_candidate(term)
    board, board_model = device_from_text(term), None
    if not (board or firmware_token or part) and catalog:
        board, board_model = research_queue.model_board(term, catalog) or (None, None)
    chip = tools.board_soc(board) if board else _chip_from_term(term)
    capability = capabilities_from_text(term)
    return {"board": board, "board_model": board_model, "chip": chip, "firmware_token": firmware_token,
            "capability": capability, "part": part}


def _dedup_key(term: str, resolved: dict) -> tuple:
    """Merge key for §3.5 dedup — SAME resolved entity, however it was worded, becomes ONE
    item. `firmware_token`/`part`/`board` are the concrete-enough entities to merge different
    wordings on (a shared bare `chip` token is NOT — two otherwise-unrelated terms that both
    merely mention 'esp32' must stay separate items, not collapse into one bucket). `part` sits
    between `firmware_token` and `board` so spacing/hyphen variants of the same chip ('esp32-c6'
    / 'esp32 c6') merge into one item regardless of exact wording. Falls back to the normalized
    term itself in every other case (nothing to merge on but the exact text)."""
    if resolved.get("firmware_token"):
        return ("fw", resolved["firmware_token"], resolved.get("board") or "")
    if resolved.get("part"):
        return ("part", resolved["part"])
    if resolved.get("board"):
        return ("board", resolved["board"])
    return ("term", term)


def _recipe_pairs() -> set[str]:
    """`{board}__{firmware}` dir names under data/recipes/ — the ground truth for 'does this
    board×firmware pairing already exist' (§4's UNCOVERED-via-board-gap case)."""
    d = REPO / "data" / "recipes"
    return {p.name for p in d.iterdir() if p.is_dir()} if d.exists() else set()


def _catalogued_part_ids() -> set[str]:
    """The real chip/part ids already in the atlas — REUSES `tools.board_refs()`'s existing
    ground-truth read of `data/socs/` + `data/modules/` (the exact dirs the atlas's `/parts/<id>`
    pages are built from — the same source `esp32-c6` already has 71 hits in via `index.json`).
    Zero new intelligence, zero hardcoded chip list: this stays correct as parts are added (§4's
    part/chip fix)."""
    refs = tools.board_refs()
    return set(refs.get("soc_ids") or []) | set(refs.get("module_ids") or [])


def _rank_or_covered(metrics: dict) -> str:
    imp = metrics.get("impressions") or 0
    ctr = metrics.get("ctr")
    pos = metrics.get("position")
    if (imp >= RANKS_POORLY_MIN_IMPRESSIONS and ctr is not None and ctr <= RANKS_POORLY_MAX_CTR
            and pos is not None and pos >= RANKS_POORLY_MIN_POSITION):
        return GAP_RANKS_POORLY
    return GAP_COVERED_OK


def _pairing_covered(board: str, firmware_token: str, recipe_pairs: set[str]) -> bool:
    """A recipe for this board, or for a variant of its family (an id that extends it by a whole `-` segment: the term
    `advanceos cardputer` names `m5cardputer`, and the firmware's recipe is `m5cardputer-adv`, the variant the project
    targets). `m5stick-c` never matches `m5stick-cplus2`: the family match is on a segment boundary, not a prefix."""
    suffix = f"__{firmware_token}"
    return any(p == f"{board}{suffix}" or (p.endswith(suffix) and p.startswith(f"{board}-")) for p in recipe_pairs)


def classify_gap(resolved: dict, firmware_ids: set[str], recipe_pairs: set[str], metrics: dict,
                 part_ids: set[str] | None = None) -> str:
    """§4 gap classification — the crux of the miner.

    A `firmware_token`, a `part` or a `board_model` is the required anchor for anything but
    UNRESOLVED: with zero-LLM, reuse-only resolution, a device-map `board`, `chip` or
    `capability` alone never identify a SPECIFIC missing catalog entity (a board-only match is
    by construction an ALREADY-catalogued board —
    device_map only maps to those — so it can't signal a gap; a bare chip or capability token
    is too generic to say what's missing). Those partial-signal terms are exactly what §4 means
    by UNRESOLVED: "high-volume unresolved clusters are a signal to Felipe" for possible new
    categories, never an authoring target.

    Given a `firmware_token`:
    - not in `firmware_ids` -> UNCOVERED (defensive: in the live pipeline the token universe
      IS `firmware_ids`, so this can't fire today, but classify_gap is a pure function tested
      on its own contract, not just the live pipeline's reachable paths).
    - `board` given and neither `{board}__{firmware_token}` nor a recipe on a variant of that board's family
      (`{board}-...`, `_pairing_covered`) exists -> UNCOVERED (the firmware is catalogued, but not for this board — a
      genuine populate/pairing gap, §6).
    - otherwise the entity already exists -> RANKS_POORLY or COVERED_OK by the D1 metrics
      (§4's high-impression/low-CTR/weak-position test, `_rank_or_covered`).

    Else, given a `part` (chip/part demand — the CHIP/PART-blindness fix, e.g. 'esp32-c6'):
    - not in `part_ids` -> UNCOVERED (a plausible chip/part id, shape-matched, that isn't
      actually catalogued yet — a real populate gap, no `board` pairing concept for parts).
    - otherwise it already exists in the atlas -> RANKS_POORLY or COVERED_OK by the same D1
      metrics test as firmware (⟨Q3 RESOLVED⟩: RANKS_POORLY is a report for Felipe+us, never an
      authoring target for Jr, same as the firmware case above).

    Else, given a `board_model` (the term IS one catalogued board's model number, e.g.
    'fnk0104s' -> freenove-fnk0104s): that board already exists -> RANKS_POORLY or COVERED_OK
    by the same D1 metrics test."""
    firmware_token = resolved.get("firmware_token")
    if firmware_token:
        if firmware_token not in firmware_ids:
            return GAP_UNCOVERED
        board = resolved.get("board")
        if board and not _pairing_covered(board, firmware_token, recipe_pairs):
            return GAP_UNCOVERED
        return _rank_or_covered(metrics)

    part = resolved.get("part")
    if part:
        if part not in (part_ids or set()):
            return GAP_UNCOVERED
        return _rank_or_covered(metrics)

    if resolved.get("board") and resolved.get("board_model"):
        return _rank_or_covered(metrics)

    return GAP_UNRESOLVED


# ═══════════════════════════ weight (SPEC §3.6) — pure, versioned ═══════════════════════════

def position_penalty(position: float | None) -> float:
    """Worse (higher) position -> bigger multiplier, i.e. impressions we rank badly for count
    more toward demand weight. v1: linear, position/10, clamped to [1, 100] so a missing or
    wild position never zeroes out or blows up the score."""
    if position is None:
        return 1.0
    return min(max(position, 1.0), 100.0) / 10.0


def gsc_weight(impressions: int, clicks: int, ctr: float | None, position: float | None) -> float:
    """impressions * (1 - ctr) * position_penalty(position) — high impressions we're NOT
    capturing (low ctr) at a bad rank count the most (§3.6)."""
    if not impressions:
        return 0.0
    if ctr is None:
        ctr = (clicks / impressions) if impressions else 0.0
    return impressions * (1 - ctr) * position_penalty(position)


def firstparty_weight(events: int, zero_result: bool) -> float:
    """First-party (D2/D3) demand is purest intent — weighted above D1/D4 (§3.6); a zero-result
    site search is the single strongest catalog-gap signal available, weighted higher still."""
    if not events:
        return 0.0
    return events * FIRST_PARTY_WEIGHT_MULTIPLIER * (ZERO_RESULT_MULTIPLIER if zero_result else 1.0)


def apply_trends_boost(weight: float, interest: int | float | None) -> float:
    """v2 (§3.6 extension): fold Google Trends relative interest (0-100) into `weight` as an
    ADDITIVE, long-tail-safe boost — new_weight = weight * (1 + TRENDS_BOOST_MAX * interest/100).

    CRITICAL INVARIANT: a missing/zero/falsy `interest` (no Trends data, a failed lookup, or a
    genuine 0 score) returns `weight` UNCHANGED — most of the site's demand is long-tail terms
    Trends has never heard of, and this must never suppress or zero them out. Only a strictly
    positive interest score raises the weight; it can never lower it."""
    if not interest:
        return weight
    return weight * (1 + TRENDS_BOOST_MAX * interest / 100)


# ═══════════════════════════ row parsing (raw Composio shapes -> plain rows) ═══════════════════════════

def _parse_gsc_rows(rows: list[dict], has_page: bool) -> list[dict]:
    """Raw `GOOGLE_SEARCH_CONSOLE_SEARCH_ANALYTICS_QUERY` rows -> plain dicts. `has_page`
    selects D1 (`dimensions=['query']`) vs D4 (`dimensions=['query','page']`) key shape."""
    out = []
    for r in rows or []:
        keys = r.get("keys") or []
        if not keys:
            continue
        raw_query = keys[0]
        term = normalize_term(raw_query)
        if not term:
            continue
        page = keys[1] if has_page and len(keys) > 1 else None
        out.append({
            "raw_term": raw_query, "term": term, "page": page,
            "impressions": int(r.get("impressions") or 0),
            "clicks": int(r.get("clicks") or 0),
            "ctr": r.get("ctr"),
            "position": r.get("position"),
        })
    return out


def _ga4_event_count(row: dict) -> int:
    metrics = row.get("metricValues") or []
    try:
        return int(float((metrics[0] or {}).get("value", 0))) if metrics else 0
    except (TypeError, ValueError):
        return 0


def _ga4_terms(raw_rows: list[dict]) -> list[dict]:
    """Per normalized term: `searches` (`search_submit` count), `zero_result_searches`
    (`search_empty` count) and `has_empty` (any `search_empty` row at all). Rows with an
    empty/placeholder term, another event name or the legacy single-dimension shape are dropped."""
    by_term: dict[str, dict] = {}
    for r in raw_rows or []:
        dims = r.get("dimensionValues") or []
        if len(dims) < 2:
            continue
        event_name = (dims[0] or {}).get("value")
        term = normalize_term((dims[1] or {}).get("value"))
        if event_name not in GA4_SITE_SEARCH_EVENTS or not term or term in GA4_PLACEHOLDER_TERMS:
            continue
        row = by_term.setdefault(term, {"term": term, "searches": 0, "zero_result_searches": 0, "has_empty": False})
        if event_name == GA4_SEARCH_SUBMIT:
            row["searches"] += _ga4_event_count(r)
        else:
            row["zero_result_searches"] += _ga4_event_count(r)
            row["has_empty"] = True
    return list(by_term.values())


def ga4_term_counts(raw_rows: list[dict]) -> list[dict]:
    """`{term, searches, zero_result_searches}` per normalized term, UNfloored — the research
    queue's input (SPEC-demand-research-queue.md)."""
    return [{k: t[k] for k in ("term", "searches", "zero_result_searches")} for t in _ga4_terms(raw_rows)]


def parse_ga4_searchterm_rows(raw_rows: list[dict]) -> tuple[list[dict], bool]:
    """Raw `GOOGLE_ANALYTICS_RUN_REPORT` rows (dims `[eventName, customEvent:q]`, metric
    `eventCount`, filtered to `GA4_SITE_SEARCH_EVENTS` — see `_pull_live`) -> one plain dict per
    normalized term + a `d2_available` flag. `events` = the term's `search_submit` count;
    `zero_result` = the term has any `search_empty` row. Case/whitespace variants merge (same
    `normalize_term()` as GSC). **FIXED 2026-11-04 (SPEC ⟨Q1⟩ amended):** the site always sent
    the term as param `q`; the miner used to query the built-in `searchTerm` dimension, which
    came back EMPTY, so D2 was blind. Rows with an empty/`(not set)`/`(other)` term, another event
    name, or the legacy single-dimension shape are dropped, never raised; `d2_available` is
    True only when at least one real term parses — otherwise the miner runs on D1/D4 only
    (§8: 'no silent degradation')."""
    parsed = [{"term": t["term"], "events": t["searches"], "zero_result": t["has_empty"]}
              for t in _ga4_terms(raw_rows)]
    return parsed, bool(parsed)


def _floor_filter_impressions(rows: list[dict], min_impressions: int = MIN_IMPRESSIONS) -> list[dict]:
    return [r for r in rows if r["impressions"] >= min_impressions]


def _floor_filter_events(rows: list[dict], min_events: int = MIN_EVENTS) -> list[dict]:
    return [r for r in rows if r["events"] >= min_events]


def _landing_pages_by_term(d4_rows: list[dict]) -> dict[str, str]:
    """Per normalized term, the D4 page with the most impressions — the 'which page does this
    query already land on' signal (§4)."""
    best: dict[str, tuple[str, int]] = {}
    for row in d4_rows:
        term, page, imp = row["term"], row["page"], row["impressions"]
        if not page:
            continue
        if term not in best or imp > best[term][1]:
            best[term] = (page, imp)
    return {term: page for term, (page, _imp) in best.items()}


# ═══════════════════════════ the pure pipeline ═══════════════════════════

def _new_group(resolved: dict) -> dict:
    return {"resolved": resolved, "raw_terms": set(), "source": set(),
            "impressions": 0, "clicks": 0, "_pos_weighted": 0.0, "events": 0,
            "zero_result": False, "landing_page": None, "display_term": None}


def build_demand_items(
    gsc_query_rows: list[dict],
    gsc_query_page_rows: list[dict] | None = None,
    ga4_searchterm_raw_rows: list[dict] | None = None,
    firmware_ids: set[str] | None = None,
    recipe_pairs: set[str] | None = None,
    today: str | None = None,
    prior_first_seen: dict[str, str] | None = None,
    part_ids: set[str] | None = None,
    trends: dict[str, int] | None = None,
    catalog: list[dict] | None = None,
    lane_yield: dict | None = None,
) -> list[dict]:
    """The pure miner (§3): normalize -> floor-filter -> resolve -> dedup/merge -> weight ->
    classify -> emit a ranked `List[DemandItem]` (schema §9), NO network. `gsc_query_rows` /
    `gsc_query_page_rows` / `ga4_searchterm_raw_rows` are the raw Composio row shapes (see
    `_pull_live`) — pass realistic fixtures here for offline testing. `part_ids` is the
    catalogued chip/part id universe (`_catalogued_part_ids()` in the live pipeline) that
    `classify_gap` checks part demand against (§4's part/chip fix). `trends` is an already-fetched
    `{normalized_query: 0..100}` Google Trends map (`analytics_cross.fetch_trends`'s return shape,
    reused verbatim, SPEC-analytics-cross.md §7) applied via `apply_trends_boost` — absent/None/{}
    degrades every item's weight to exactly its pre-Trends value (§3.6 extension). `catalog` is
    `research_queue.load_catalog()`'s read-only index, used by `resolve_entity` to resolve a
    board by its model number; None skips that rule."""
    firmware_ids = firmware_ids if firmware_ids is not None else set()
    recipe_pairs = recipe_pairs if recipe_pairs is not None else set()
    part_ids = part_ids if part_ids is not None else set()
    trends = trends or {}
    today = today or dt.date.today().isoformat()
    prior_first_seen = prior_first_seen or {}

    d1_rows = _floor_filter_impressions(_parse_gsc_rows(gsc_query_rows or [], has_page=False))
    d4_rows = _parse_gsc_rows(gsc_query_page_rows or [], has_page=True)
    landing_pages = _landing_pages_by_term(d4_rows)

    ga4_parsed, _d2_available = parse_ga4_searchterm_rows(ga4_searchterm_raw_rows or [])
    ga4_parsed = _floor_filter_events(ga4_parsed)

    groups: dict[tuple, dict] = {}

    for row in d1_rows:
        resolved = resolve_entity(row["term"], firmware_ids, catalog)
        key = _dedup_key(row["term"], resolved)
        g = groups.setdefault(key, _new_group(resolved))
        g["raw_terms"].add(row["raw_term"])
        g["source"].add("gsc_query")
        g["impressions"] += row["impressions"]
        g["clicks"] += row["clicks"]
        g["_pos_weighted"] += (row["position"] or 0) * row["impressions"]
        g["display_term"] = g["display_term"] or row["term"]
        page = landing_pages.get(row["term"])
        if page:
            g["landing_page"] = page

    for row in ga4_parsed:
        resolved = resolve_entity(row["term"], firmware_ids, catalog)
        key = _dedup_key(row["term"], resolved)
        g = groups.setdefault(key, _new_group(resolved))
        g["raw_terms"].add(row["term"])
        g["source"].add("ga4_sitesearch")
        g["events"] += row["events"]
        g["zero_result"] = g["zero_result"] or bool(row.get("zero_result"))
        g["display_term"] = g["display_term"] or row["term"]

    items = []
    for g in groups.values():
        impressions, clicks = g["impressions"], g["clicks"]
        ctr = round(clicks / impressions, 4) if impressions else None
        position = round(g["_pos_weighted"] / impressions, 1) if impressions else None
        events = g["events"]
        term = g["display_term"]
        base_weight = round(
            gsc_weight(impressions, clicks, ctr, position) + firstparty_weight(events, g["zero_result"]), 2)
        weight = round(apply_trends_boost(base_weight, trends.get(term)), 2)
        gap = classify_gap(g["resolved"], firmware_ids, recipe_pairs,
                           {"impressions": impressions, "ctr": ctr, "position": position}, part_ids)
        resolved_out = g["resolved"] if any(g["resolved"].values()) else None
        items.append({
            "term": term,
            "raw_terms": sorted(g["raw_terms"]),
            "source": sorted(g["source"]),
            # ② LEDGER (docs/DARK-FACTORY.md, 2026-12-05): every source the item came from, and the yield of the lane
            # that works it (the demand lane's newest row in docs/telemetry/lane-yield.jsonl, or None)
            "sources": sorted({SOURCE_SHORT.get(s, s) for s in g["source"]} | ({"trends"} if trends.get(term) else set())),
            "lane_yield": ({k: lane_yield.get(k) for k in ("lane", "week", "per_page", "pages", "source")}
                           if lane_yield else None),
            "impressions": impressions or None, "clicks": clicks or None, "ctr": ctr, "position": position,
            "events": events or None, "zero_result": g["zero_result"] if events else None,
            "weight": weight,
            "trends_interest": trends.get(term),      # the Trends score the weight carried, or None (auditable)
            "resolved": resolved_out,
            "gap": gap,
            "landing_page": g["landing_page"],
            "first_seen": prior_first_seen.get(term, today),
            "last_seen": today,
        })
    items.sort(key=lambda it: it["weight"], reverse=True)
    return items


# ═══════════════════════════ the network-touching functions ═══════════════════════════

def _pull_trends(gsc_query_rows: list[dict]) -> dict[str, int]:
    """Fetches Google Trends interest for the mined, normalized query terms — REUSES
    `analytics_cross.fetch_trends` verbatim (SPEC-analytics-cross.md §7), not forked here. Terms
    are the same `normalize_term()` every other row in this module goes through, so trend map
    keys line up exactly with `build_demand_items`'s `display_term`. `fetch_trends` itself never
    raises (degrades to `{}` on any pytrends/import/network failure); this wrapper adds one more
    layer of defense so a Trends outage can never take down `_pull_live()` / snapshot writing."""
    # pytrends takes 5 terms a call: send the five with the most impressions (2026-11-18; before, the
    # first five alphabetically), so the boost reaches the demand that matters and the choice is auditable.
    by_term: dict[str, int] = {}
    for r in gsc_query_rows or []:
        if r.get("keys"):
            t = normalize_term(r["keys"][0])
            by_term[t] = by_term.get(t, 0) + int(r.get("impressions") or 0)
    terms = sorted(by_term, key=lambda t: (-by_term[t], t))[:analytics_cross.TRENDS_KW_LIST_CAP]
    analytics_cross.LAST_TRENDS_ERROR = None
    try:
        return analytics_cross.fetch_trends(terms)
    except Exception as e:  # noqa: BLE001
        analytics_cross.LAST_TRENDS_ERROR = f"{type(e).__name__}: {str(e)[:160]}"
        return {}


def _pull_live(days: int = WINDOW_DAYS) -> dict:
    """Pulls D1/D4 (GSC) and attempts D2 (GA4 site search, `customEvent:q`) via **Composio**, reusing
    `telemetry.py`'s auth VERBATIM (same `KEY`/`ENTITY`/`GA4_PROPERTY`/`GSC_SITE`, same `_ex()`
    executor — not forked), then fetches Google Trends once for the mined terms (`_pull_trends`,
    reusing `analytics_cross.fetch_trends`). These are the ONLY network-touching functions in
    this module; everything else (`build_demand_items` and everything it calls) is pure.
    Importing `telemetry` never requires a composio key/package (it builds the client on the first
    `_ex()` call), so `test_demand.py` stays fully offline, per SPEC Phase 1."""
    # The window ends two UTC days back, like the weekly digest (telemetry.completed_window): GSC and
    # GA4 finish a day's rows about 48 h later, so a window ending today held partial last days (2026-11-18).
    S, E = telemetry.completed_window(days)

    gsc_query = telemetry._ex("GOOGLE_SEARCH_CONSOLE_SEARCH_ANALYTICS_QUERY",
        {"siteUrl": telemetry.GSC_SITE, "startDate": S, "endDate": E,
         "dimensions": ["query"], "rowLimit": 500})
    # page totals (no query dimension, so no privacy filter): which pages already earn impressions, and where they
    # rank (united plan pilot E, 2026-11-26). A failure leaves them empty; the steer never depends on them.
    gsc_page = telemetry._ex("GOOGLE_SEARCH_CONSOLE_SEARCH_ANALYTICS_QUERY",
        {"siteUrl": telemetry.GSC_SITE, "startDate": S, "endDate": E,
         "dimensions": ["page"], "rowLimit": 1000})
    gsc_query_page = telemetry._ex("GOOGLE_SEARCH_CONSOLE_SEARCH_ANALYTICS_QUERY",
        {"siteUrl": telemetry.GSC_SITE, "startDate": S, "endDate": E,
         "dimensions": ["query", "page"], "rowLimit": 500})
    ga4_searchterm = telemetry._ex("GOOGLE_ANALYTICS_RUN_REPORT",
        {"property": telemetry.GA4_PROPERTY, "dateRanges": [{"startDate": S, "endDate": E}],
         "dimensions": [{"name": "eventName"}, {"name": "customEvent:q"}],
         "metrics": [{"name": "eventCount"}],
         "dimensionFilter": {"filter": {"fieldName": "eventName",
                                        "inListFilter": {"values": list(GA4_SITE_SEARCH_EVENTS)}}}})

    gsc_query_rows = (gsc_query or {}).get("rows") or []

    return {
        "window": {"start": S, "end": E},
        "gsc_query_rows": gsc_query_rows,
        "gsc_query_page_rows": (gsc_query_page or {}).get("rows") or [],
        "gsc_page_rows": (gsc_page or {}).get("rows") or [],
        "ga4_searchterm_raw_rows": (ga4_searchterm or {}).get("rows") or [],
        "ga4_pull_ok": ga4_searchterm is not None,  # `_ex` returns None on a Composio failure
        "gsc_pull_ok": gsc_query is not None,       # a GSC failure must never land a GA4-only steer (2026-11-18)
        "trends": _pull_trends(gsc_query_rows),
        "trends_error": analytics_cross.LAST_TRENDS_ERROR,   # set by the _pull_trends call on the line above
    }


# ═══════════════════════════ snapshot + digest (SPEC §9 / §12) ═══════════════════════════

def _latest_prior_snapshot(demand_dir: Path = DEMAND_DIR) -> list[dict]:
    """The most recent dated snapshot's items (for carrying `first_seen` forward), or []."""
    if not demand_dir.exists():
        return []
    files = sorted(p for p in demand_dir.glob("*.json") if demand_signal.is_dated_snapshot(p))
    if not files:
        return []
    try:
        data = json.loads(files[-1].read_text())
    except Exception:
        return []
    return data.get("items") or []


def _prior_first_seen_map(prior_items: list[dict]) -> dict[str, str]:
    return {it["term"]: it["first_seen"] for it in prior_items if it.get("term") and it.get("first_seen")}


def page_totals(rows: list) -> list[dict]:
    """GSC page rows -> [{page (path), clicks, impressions, position}], most impressions first."""
    from urllib.parse import unquote, urlsplit
    out = []
    for r in rows or []:
        keys = r.get("keys") or []
        if not keys:
            continue
        path = unquote(urlsplit(keys[0]).path)
        if path != "/" and path.endswith("/"):
            path = path[:-1]
        out.append({"page": path, "clicks": int(r.get("clicks") or 0), "impressions": int(r.get("impressions") or 0),
                    "position": round(float(r.get("position") or 0), 2)})
    return sorted(out, key=lambda x: (-x["impressions"], x["page"]))


def write_snapshot(items: list[dict], d2_available: bool, window: dict,
                   today: str | None = None, demand_dir: Path = DEMAND_DIR, gsc_pull_ok: bool = True,
                   pages: list | None = None, trends_error: str | None = None) -> Path:
    """Git-tracked, auditable, diffable — `docs/demand/<date>.json` (§9)."""
    today = today or dt.date.today().isoformat()
    demand_dir.mkdir(parents=True, exist_ok=True)
    path = demand_dir / f"{today}.json"
    payload = {
        "date": today, "window": window, "weight_formula_version": WEIGHT_FORMULA_VERSION,
        "d2_available": d2_available, "gsc_pull_ok": bool(gsc_pull_ok), "count": len(items), "items": items,
        # Google Trends is unofficial and rate-limited: a failed pull is recorded, never silent (2026-12-04).
        "trends_ok": trends_error is None, "trends_error": trends_error,
    }
    if pages is not None:
        payload["pages"] = pages
    path.write_text(json.dumps(payload, indent=1))
    return path


def write_unresolved(items: list[dict], demand_dir: Path = DEMAND_DIR) -> Path:
    """`docs/demand/unresolved.json` — high-volume UNRESOLVED clusters for Felipe, a review
    list (§4/§9). Never an authoring input."""
    unresolved = sorted((it for it in items if it["gap"] == GAP_UNRESOLVED),
                        key=lambda it: it["weight"], reverse=True)
    demand_dir.mkdir(parents=True, exist_ok=True)
    path = demand_dir / "unresolved.json"
    path.write_text(json.dumps({"count": len(unresolved), "items": unresolved}, indent=1))
    return path


_GAP_EMOJI = {GAP_UNCOVERED: "🆕", GAP_RANKS_POORLY: "📉", GAP_COVERED_OK: "✅", GAP_UNRESOLVED: "❓"}


def _d2_status_line(d2_available: bool, d2_pull_failed: bool) -> str:
    """The digest's D2 line. 'Live' is PARTIAL coverage, never all site searches: the bounded
    producer contract sends `q` only for eligible exact model tokens and is still rolling out
    (not yet deployed everywhere), so the window may also hold legacy free-form terms. The line
    must not claim the live producer already enforces that restriction."""
    # d2_available: at least one valid non-placeholder term parsed (see parse_ga4_searchterm_rows).
    if d2_pull_failed:
        return "🔴 D2 blind: GA4 site-search pull failed (customEvent:q) — check Composio/GA4"
    if not d2_available:
        return "🔴 D2 blind: no site-search terms in GA4 this window (customEvent:q)"
    return ("🟢 D2 live (partial coverage): GA4 q is live — the bounded producer contract sends q "
            "only for eligible exact model tokens; it is rolling out, not yet deployed everywhere, "
            "and this window may include legacy free-form terms")


def build_digest(items: list[dict], d2_available: bool, window: dict, top_n: int = 10,
                 d2_pull_failed: bool = False) -> str:
    """The Telegram digest (§12 Phase 1: 'ship the ranked demand snapshot to Telegram for
    Felipe to eyeball vs reality'). Surfaces top demand + gap labels + the D2-blind note.

    Gap labels (`RANKS_POORLY`, `COVERED_OK`, ...) are ALWAYS wrapped in backticks: Telegram's
    legacy Markdown `parse_mode` treats a bare `_` as an (un-escaped, unmatched) italic
    delimiter, so a raw 'RANKS_POORLY' in the message text 400s the whole send — caught by
    actually sending a live digest, not just by the offline tests. Inside a code span the
    parser doesn't look for formatting characters at all, so this is the fix, not an escape
    hack."""
    uncovered = [it for it in items if it["gap"] == GAP_UNCOVERED]
    ranks_poorly = [it for it in items if it["gap"] == GAP_RANKS_POORLY]
    unresolved = [it for it in items if it["gap"] == GAP_UNRESOLVED]

    lines = [
        f"🎯 *Jr — demand mine* (read-only, Phase 1) · {window.get('start')}→{window.get('end')}",
        f"📊 {len(items)} demand items · {len(uncovered)} `{GAP_UNCOVERED}` · "
        f"{len(ranks_poorly)} `{GAP_RANKS_POORLY}` (report) · {len(unresolved)} `{GAP_UNRESOLVED}`",
        "",
        "*Top demand* (ranked by weight):",
    ]
    for it in items[:top_n]:
        bits = [f"w={it['weight']}", f"`{it['gap']}`"]
        if it.get("impressions"):
            bits.append(f"imp {it['impressions']}")
        if it.get("events"):
            bits.append(f"events {it['events']}")
        lines.append(f"  {_GAP_EMOJI[it['gap']]} `{it['term']}` — " + " · ".join(bits))

    if ranks_poorly:
        lines += ["", f"*`{GAP_RANKS_POORLY}` — report for Felipe+us (content/SEO, never Jr's authoring path):*"]
        for it in ranks_poorly[:5]:
            lines.append(f"  📉 `{it['term']}` — imp {it['impressions']}, ctr {it['ctr']}, pos {it['position']}")

    lines.append("")
    lines.append(_d2_status_line(d2_available, d2_pull_failed))
    return "\n".join(lines)


# ═══════════════════════════ orchestrator (READ-ONLY) ═══════════════════════════

def mine(days: int = WINDOW_DAYS, send_telegram: bool = True, demand_dir: Path = DEMAND_DIR) -> dict:
    """Pull -> build -> write snapshot -> digest. **READ-ONLY** — no authoring, no PRs, no
    catalog writes (SPEC §12 Phase 1). Does not touch `jr-daily` or `jr/scorer.py`."""
    live = _pull_live(days)
    firmware_ids = tools.catalogued_firmware_ids()
    recipe_pairs = _recipe_pairs()
    part_ids = _catalogued_part_ids()
    catalog = research_queue.load_catalog(REPO)
    today = dt.date.today().isoformat()
    prior_first_seen = _prior_first_seen_map(_latest_prior_snapshot(demand_dir))

    ga4_raw = live["ga4_searchterm_raw_rows"]
    _, d2_available = parse_ga4_searchterm_rows(ga4_raw)

    items = build_demand_items(
        live["gsc_query_rows"], live["gsc_query_page_rows"], ga4_raw,
        firmware_ids=firmware_ids, recipe_pairs=recipe_pairs,
        today=today, prior_first_seen=prior_first_seen, part_ids=part_ids,
        trends=live.get("trends"), catalog=catalog,
        lane_yield=ly.latest(ly.read_rows(REPO / ly.RELPATH)).get(DEMAND_LANE),
    )
    write_snapshot(items, d2_available, live["window"], today, demand_dir, gsc_pull_ok=live.get("gsc_pull_ok", True),
                   pages=page_totals(live.get("gsc_page_rows")), trends_error=live.get("trends_error"))
    write_unresolved(items, demand_dir)
    try:
        research_line, research = update_research_queue(ga4_raw, today, live["window"], demand_dir)
    except Exception as e:  # noqa: BLE001 — the research lane must never block the demand steer
        research = {"error": f"{type(e).__name__}: {e}"}
        research_line = f"🔴 research queue NOT updated: {research['error'][:160]}"
    digest = build_digest(items, d2_available, live["window"],
                          d2_pull_failed=not live.get("ga4_pull_ok", True)) + "\n" + research_line
    if live.get("trends_error"):
        digest += f"\n🟠 Google Trends not read: {live['trends_error'][:120]}"
    if not live.get("gsc_pull_ok", True):
        digest = "🔴 GSC blind: the Search Console pull failed — this snapshot carries no search demand and the runner will not land it\n" + digest
    if send_telegram:
        notify.send_telegram(digest)
    return {"items": items, "digest": digest, "d2_available": d2_available, "research": research}


def update_research_queue(ga4_raw_rows: list[dict], today: str, window: dict,
                          demand_dir: Path = DEMAND_DIR) -> tuple[str, dict]:
    """The zero-result research lane (SPEC-demand-research-queue.md): every UNfloored GA4 term
    that returned nothing becomes (or refreshes) a candidate in `research-queue.json`, classified
    against the catalog read-only. `today` is the intake date; `window` is the {start, end} the
    GA4 pull queried, stored as the counts' provenance. Returns (digest line, run report). Writes
    only that file."""
    path = demand_dir / research_queue.QUEUE_NAME
    queue, report = research_queue.update_queue(
        research_queue.load_queue(path), ga4_term_counts(ga4_raw_rows),
        research_queue.load_catalog(REPO), today, source=GA4_RESEARCH_SOURCE, window=window)
    research_queue.write_queue(queue, path)
    return research_queue.digest_line(queue, report), report


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="EspAtlas Jr read-only demand miner")
    ap.add_argument("--telegram", action="store_true", help="also send the digest to Telegram (off by default)")
    args = ap.parse_args(argv)
    result = mine(send_telegram=args.telegram)
    print(result["digest"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
