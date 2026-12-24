"""EspAtlas Jr — the deterministic launcher-catalog DRAIN (jr/drain.py).

Replaces agent.py's LLM authoring loop for the Launcher-catalog source (SPEC-espatlas-jr.md
§3b: "the primary firmware source, drained FIRST"). Same plumbing (tools.py: fetch_launcher_
catalog, catalogued_firmware_ids, _catalogued_repos_and_tokens, author_firmware_and_recipes,
run_guard), but the judgment step — decide category/board/chip/capabilities, or skip — is
scorer.score_entry() (jr/scorer.py), a pure function with ZERO LLM calls. agent.py/run.py
(jr-daily) are untouched by this module and never imported here.

Pipeline (run_drain, the orchestrator):
  1. fetch_launcher_catalog() — the ~2,500-entry backlog.
  2. prefilter() — cheap, no-network dedup (already-catalogued repo/owner, name-token port/
     variant match, noise tokens) + download-desc sort. Bounds how many entries ever need a
     GitHub API call — the catalog is too large to `gh api` every entry every run.
  3. score_candidates() — for the top `fetch_limit` prefiltered entries, fetch real GitHub repo
     metadata + README title, then score_entry() decides authored (clean, mappable, real repo)
     or skip (fork/port/noise/no-board-evidence/chip-mismatch/etc — scorer.py's own gates).
  4. rank_juicy() — "juicy" = real popularity: launcher downloads AND real GitHub stars,
     combined by rank-sum (neither signal's raw scale dominates the other).
  5. cap_categories() — at most `max_per_category` per firmware_category, so a batch is
     pentest/mesh/home/... diverse, not 20 near-identical pentest tools.
  6. author_selected() — author each surviving candidate as firmware + recipe (cite-or-omit,
     the SAME author_firmware_and_recipes() the old agent used), immediately guard-checking it;
     a guard-red candidate is rolled back and reported, never left half-written, and never
     poisons the rest of the batch.
  7. A final tools.run_guard() over the whole result — the batch is done only when this is green.

    python drain.py                 # real run: fetch, score, author, guard, print a report
"""
from __future__ import annotations
import re
import sys
from collections import defaultdict
from pathlib import Path

_JR_DIR = Path(__file__).resolve().parent
if str(_JR_DIR) not in sys.path:
    sys.path.insert(0, str(_JR_DIR))
import board_alias  # noqa: E402
import device_evidence  # noqa: E402
import forks  # noqa: E402
import ledger  # noqa: E402
import tools  # noqa: E402
import writers  # noqa: E402
from scorer import FORK_FLOOR, NOISE_TOKENS, STAR_FLOOR, clears_popularity_floor, score_entry  # noqa: E402

MAX_PER_CATEGORY = 4
BATCH_SIZE = 20
# Only the top-N prefiltered (cheap, no-network) candidates ever get a `gh api` fetch — the
# launcher catalog runs to ~2,500 entries and every entry would mean two live GitHub API calls
# (repo + README), which does not fit a bounded batch run. 120 comfortably covers enough clean
# candidates to fill a 20-item, 4-per-category batch even after scorer skips + category capping
# thin some of them out, without risking a timeout on the full catalog.
PREFILTER_LIMIT = 120


def _owner_repo(github_url: str) -> str:
    fn = (github_url or "").strip().rstrip("/").replace("https://github.com/", "").lower()
    return "/".join(fn.split("/")[:2])


def prefilter(entries: list[dict], catalogued_repos: set[str], catalogued_tokens: set[str],
             ledger_state: dict | None = None) -> list[dict]:
    """Cheap, no-network pre-filter over the FULL launcher catalog. Mirrors the dedup checks
    score_entry() itself performs (repo/owner match, name-token port/variant match) plus
    scorer.NOISE_TOKENS (games/emulators/platforms) — run BEFORE any GitHub API call, not
    instead of the real scorer gate later (score_entry() is still the authority; this only
    bounds how many entries reach it). Also skips any entry whose repo is already in
    `ledger_state` (jr/ledger.py) with a BLOCKING status (proposed/rejected) — the repo-level half
    of deliverable 3's dedup gate, so a second drain within the same review window doesn't even
    fetch metadata for something it already proposed or a human already rejected. `ledger_state`
    defaults to None (no ledger check) so this stays backward compatible with callers that never
    pass one. Returns the survivors sorted by launcher `download` popularity, descending."""
    out = []
    for e in entries:
        gh = (e.get("github") or "").strip()
        if not gh.startswith("http"):
            continue
        fn = gh.rstrip("/").replace("https://github.com/", "").lower()
        owner_repo = "/".join(fn.split("/")[:2])
        if not owner_repo or "/" not in owner_repo:
            continue
        if owner_repo in catalogued_repos or fn.split("/")[0] in catalogued_repos:
            continue
        if ledger_state and ledger.is_blocked(ledger_state, repo=owner_repo):
            continue
        # A repo already scored-and-skipped for being below the popularity floor (recorded "seen",
        # SPEC-firmware-floor.md) must not be re-fetched every run — the whole point of the ledger note.
        if ledger_state and ledger.is_seen(ledger_state, repo=owner_repo):
            continue
        name = e.get("name") or ""
        name_tokens = {t for t in re.split(r"[-_\s]", name.lower()) if len(t) >= 4}
        if name_tokens & catalogued_tokens:
            continue
        name_low = f" {name.lower()} "
        if any(t in name_low for t in NOISE_TOKENS):
            continue
        out.append(e)
    out.sort(key=lambda e: e.get("download") or 0, reverse=True)
    return out


def _readme_title(text: str | None) -> str | None:
    """First markdown heading in a README, or None — the citable `readme_title` score_entry's
    board-mapping reads (device_from_text checks name, then description, then this)."""
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("#"):
            return line.lstrip("#").strip() or None
    return None


_README_BODY_CAP = 20000


_LIBRARY_MANIFEST_FILES = ("library.properties", "library.json")


def default_fetch_meta(github_url: str) -> dict:
    """The real fetch_meta: repo API fields (tools.fetch_github_repo — full_name, fork, source,
    stars, description, license) plus a readme_title extracted from tools.fetch_github_readme,
    the README body itself (capped to _README_BODY_CAP chars, to bound regex cost in
    scorer.device_from_text) as the LOWEST-priority board-evidence text — see score_entry — and
    has_library_manifest: whether the repo root ships an Arduino/PlatformIO library.properties or
    library.json (scorer's strongest library-vs-firmware signal, since a library's own
    description doesn't always self-identify — e.g. m5ez/m5ez). At most those two cheap
    `gh api .../contents/<file>` existence checks; the second is skipped once the first hits."""
    meta = tools.fetch_github_repo(github_url)
    if not meta or meta.get("error"):
        return meta
    meta = dict(meta)
    # Fetch enough of the README for board detection: support tables sit deep in long READMEs
    # (GhostESP names its boards past char 11k), and fetch_github_readme defaults to only 3500.
    readme = tools.fetch_github_readme(github_url, max_chars=_README_BODY_CAP)
    meta["readme_title"] = _readme_title(readme)
    meta["readme_body"] = (readme or "")[:_README_BODY_CAP]
    meta["has_library_manifest"] = any(tools.github_file_exists(github_url, f)
                                       for f in _LIBRARY_MANIFEST_FILES)
    return meta


def default_device_evidence(owner_repo: str, ref: str | None) -> dict:
    """The live device-build evidence check (jr/device_evidence.check over `gh api` + raw)."""
    return device_evidence.check(owner_repo, ref=ref)


def score_candidates(entries: list[dict], catalogued_repos: set[str], catalogued_tokens: set[str],
                     fetch_meta=default_fetch_meta, ledger_state: dict | None = None,
                     resolve_source=None, evidence=None) -> tuple[list[dict], list[dict]]:
    """Fetch real GitHub metadata for each (already-prefiltered) entry and hand it to
    score_entry() — the ONE judgment call in this whole pipeline, and it's deterministic. Once
    score_entry() derives the candidate's firmware id (only knowable after a live fetch — the id
    is slugged from the repo name), also checks that id (and its repo) against `ledger_state`: an
    id already proposed or rejected is skipped here even if its repo slipped past prefilter's
    cheaper repo-only check (e.g. two different repos that would slug to the same id) —
    deliverable 3's id-level half of the dedup gate. `ledger_state` defaults to None (no ledger
    check). Returns (scored, skipped): `scored` entries carry the authored record plus the
    popularity signals (`download`, `stars`) and a citable `description` for the firmware body;
    `skipped` entries carry {name, github, reason} for reporting.

    `resolve_source` (default None — no fork resolution, the pre-existing behavior, so callers
    that don't pass it are unaffected) is an injected `(owner, repo) -> {full_name, stars,
    forks}` callable (e.g. `lambda owner, repo: forks.resolve_source(owner, repo, forks.
    default_api)` for a live run) — jr/forks.py's fork -> canonical-source resolution. When
    given, every scored candidate is authored under its resolved SOURCE repo's identity
    (url/maintainer/stars/forks), never the fork's own thin stats, and a source already
    represented (catalogued, or another candidate in THIS batch already resolved to it) is
    skipped rather than authored twice under two different firmware ids.

    `evidence` is an `(owner_repo, ref) -> device_evidence.check result` callable (default:
    default_device_evidence, live). Run LAST — only for a candidate every cheaper gate kept — on
    the repo actually being authored: one with no ESP target is skipped `not_device_firmware`,
    `needs_review_target` (an ambiguous signal; the skip carries `review` {kind, url, why} for the
    owner) or `device_evidence_unreadable`, carrying id+repo so the caller can remember it (review
    finding 3: a Go server admitted as ESP32-S3 firmware on its topics)."""
    scored, skipped = [], []
    seen_sources: set[str] = set()
    for e in entries:
        gh = (e.get("github") or "").strip()
        meta = fetch_meta(gh)
        if not meta or meta.get("error"):
            skipped.append({"name": e.get("name"), "github": gh,
                            "reason": f"repo_unresolved: {meta.get('error') if meta else 'no metadata'}"})
            continue
        result = score_entry(e, meta, catalogued_repos, catalogued_tokens)
        owner_repo = _owner_repo(gh)
        pre_ev = None
        if result["decision"] != "authored" and result["reason"].startswith("no_board_evidence"):
            # A build-file board (2026-11-17): the prose names no catalogued board, but the repo's own
            # platformio.ini / sketch.yaml may. The gate below reads those files anyway: run it now, take
            # the first catalogued board its targets name (a chip is never one), score again with it as
            # the hint, and reuse the result below — one gate run, zero extra calls.
            pre_ev = (evidence or default_device_evidence)(owner_repo, meta.get("default_branch"))
            if pre_ev.get("ok"):
                built_board, _signal = device_evidence.board_from_targets(pre_ev, board_alias.atlas_boards(Path(tools.REPO)))
                if built_board:
                    result = score_entry(e, meta, catalogued_repos, catalogued_tokens, board_hint=built_board)
        if result["decision"] != "authored":
            skipped.append({"name": e.get("name"), "github": gh, "reason": result["reason"]})
            continue
        rec = result["record"]
        stars, forks_count = meta.get("stars") or 0, meta.get("forks") or 0

        if resolve_source is not None:
            owner, repo = owner_repo.split("/", 1)
            source = resolve_source(owner, repo) or {}
            source_full = (source.get("full_name") or owner_repo).lower()
            if source_full in catalogued_repos or source_full in seen_sources:
                skipped.append({"name": e.get("name"), "github": gh,
                                "reason": f"fork_source_already_represented: {source_full}"})
                continue
            seen_sources.add(source_full)
            if source_full != owner_repo:
                rec["url"] = f"https://github.com/{source['full_name']}"
                rec["maintainer"] = source["full_name"].split("/")[0]
                stars, forks_count = source.get("stars", stars), source.get("forks", forks_count)

        if ledger_state:
            ledger_record = ledger.lookup(ledger_state, firmware_id=rec["id"], repo=owner_repo)
            if ledger_record and ledger_record["status"] in ledger.BLOCKING_STATUSES:
                skipped.append({"name": e.get("name"), "github": gh,
                                "reason": f"already_{ledger_record['status']}: '{rec['id']}' is in the proposed ledger"})
                continue
        # Popularity floor (SPEC-firmware-floor.md): author only if the candidate clears ANY of
        # four signals — stars >= STAR_FLOOR, forks >= FORK_FLOOR, an independent editorial
        # home, or the launcher's own download count >= DOWNLOAD_FLOOR (the M5Launcher/
        # Evil-Cardputer/Doom-for-Cardputer class: a repo nobody stars because installing it
        # never requires visiting GitHub). Below all four is filler: skip it, tagged
        # "below-popularity-floor", carrying id+repo so run_drain can record it "seen" in the
        # ledger (so it isn't re-fetched every run). NEW-authoring only.
        if not clears_popularity_floor(stars, forks_count, meta.get("homepage"), e.get("download")):
            skipped.append({"name": e.get("name"), "github": gh, "reason": "below-popularity-floor",
                            "firmware_id": rec["id"], "repo": owner_repo,
                            "stars": stars, "forks": forks_count})
            continue
        authored_repo = _owner_repo(rec["url"])
        if pre_ev is not None and authored_repo == owner_repo:
            ev = pre_ev
        else:
            ev = (evidence or default_device_evidence)(authored_repo, meta.get("default_branch") if authored_repo == owner_repo else None)
        if not ev.get("ok"):
            skip = {"name": e.get("name"), "github": gh, "reason": device_evidence.reject_reason(ev),
                    "firmware_id": rec["id"], "repo": authored_repo}
            if ev.get("verdict") == device_evidence.NEEDS_REVIEW:
                skip["review"] = device_evidence.review_note(ev)
            skipped.append(skip)
            continue
        scored.append({
            "record": rec,
            "download": e.get("download") or 0,
            "stars": stars,
            "forks": forks_count,
            "homepage": meta.get("homepage"),
            "description": (meta.get("description") or e.get("description") or "").strip(),
            "repo_id": meta.get("id"),   # the GitHub id THIS fetch read, carried with its own candidate
            "github": gh,                # the url the prefilter keys on, so a refusal can be remembered under it
        })
    return scored, skipped


def device_skips(skipped: list[dict]) -> list[dict]:
    """The skips the device-build evidence gate made (not_device_firmware / needs_review_target /
    unreadable); a deferred check is neither."""
    keys = (device_evidence.NOT_DEVICE_FIRMWARE, device_evidence.NEEDS_REVIEW_TARGET, device_evidence.EVIDENCE_UNREADABLE)
    return [s for s in skipped if str(s.get("reason", "")).split(":")[0] in keys]


def rank_juicy(scored: list[dict]) -> list[dict]:
    """"Juicy" = real popularity: launcher downloads AND real GitHub stars (SPEC §3b: real
    stars, never the launcher's own near-zero like-count) — a genuine AND, not an OR. Combined
    by the PRODUCT of each signal's reverse rank position (not raw value: downloads run into the
    tens of thousands while stars rarely pass a few thousand, so summing/multiplying raw numbers
    would let downloads alone decide every time). Reverse-rank product means an entry maxed on
    exactly one axis and near-zero on the other scores no better than a middling entry that's
    decent on both — a single-axis outlier isn't allowed to buy its way to the top; it has to
    actually be popular by both measures. No invented weighting constant, just rank position."""
    if not scored:
        return []
    n = len(scored)
    by_download = sorted(scored, key=lambda s: s["download"], reverse=True)
    dl_rank = {id(s): i for i, s in enumerate(by_download)}
    by_stars = sorted(scored, key=lambda s: s["stars"], reverse=True)
    star_rank = {id(s): i for i, s in enumerate(by_stars)}
    return sorted(scored, key=lambda s: (n - dl_rank[id(s)]) * (n - star_rank[id(s)]), reverse=True)


def cap_categories(ranked: list[dict], max_per_category: int = MAX_PER_CATEGORY,
                   batch_size: int = BATCH_SIZE) -> tuple[list[dict], list[dict]]:
    """Greedily fill the batch (already juicy-ranked, most popular first) up to `batch_size`,
    skipping any entry whose category already hit `max_per_category` — so the batch spreads
    across pentest/mesh/home/... instead of being N near-identical entries in one category.
    Returns (selected, dropped_for_cap)."""
    counts: dict[str, int] = defaultdict(int)
    selected, dropped = [], []
    for s in ranked:
        if len(selected) >= batch_size:
            dropped.append(s)
            continue
        cat = s["record"]["category"]
        if counts[cat] >= max_per_category:
            dropped.append(s)
            continue
        selected.append(s)
        counts[cat] += 1
    return selected, dropped


def _cleanup(firmware_id: str) -> None:
    """Remove a rolled-back candidate's firmware dir and recipe dir(s).

    No longer touches apps/core/tests/test_coverage_matrix.py: authoring stopped writing a
    coverage run-case, so there is nothing to unwind. The gate that needed one was removed by
    cdb9fd8, and the drain never staged the test file it was editing anyway."""
    import shutil
    shutil.rmtree(tools.FIRMWARE_DIR / firmware_id, ignore_errors=True)
    for rdir in (tools.REPO / "data/recipes").glob(f"*__{firmware_id}"):
        shutil.rmtree(rdir, ignore_errors=True)


def live_evidence_gate(board: str, owner_repo: str, catalog: dict) -> tuple[str | None, str | None, list]:
    """(board to write or None, receipt or None, refusals) for one topic-stage edge: the receipt guard's OWN
    live check (scripts/receipt_guard.live_sources: the repo's description, README, root platformio.ini and
    release asset names) through writers.evidence_gate, the gate stage_admit runs (SPEC-jr-review-routing.md
    §7). So a recipe the drain writes carries the receipt the tick canary's guard re-checks. An upstream that
    cannot be read is no verdict: the board comes back with no receipt (the recipe is written as before and
    waits for a reviewer)."""
    scripts = str(_JR_DIR.parent / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import receipt_guard  # noqa: E402  (scripts/, imported late: it imports jr/ itself)
    try:
        sources = receipt_guard.live_sources(owner_repo)
    except Exception:  # noqa: BLE001 — Unreadable or a transport error: no verdict, never a refusal
        return board, None, []
    return writers.evidence_gate(board, sources, catalog)


def author_selected(selected: list[dict], existing_ids: set[str] | None = None,
                    today: str | None = None, authored_candidates: list | None = None,
                    gate=None) -> tuple[list[str], list[dict]]:
    """Author each selected candidate as firmware + recipe via the SAME tools.
    author_firmware_and_recipes() the old LLM loop used, then immediately run_guard() it — a
    record that reds the guard is rolled back (never left half-written) and reported with why,
    and never poisons the rest of the batch. `existing_ids` seeds the in-batch id-dedup set
    (default: the real catalogued_firmware_ids()) so two candidates that would slug to the same
    firmware_id, or a candidate matching something already in the atlas, can't collide. Threads
    each candidate's popularity (stars + forks from repo_meta, PLUS the launcher's own download
    count — the fourth floor signal — PLUS `homepage`, the third floor signal, SPEC-firmware-
    floor.md) and `today` (the run date; injectable for deterministic tests) into authoring so a
    dated `popularity` snapshot is persisted on every authored firmware. Persisting downloads or
    an editorial homepage matters even when stars/forks alone already clear the floor: a record
    that clears ONLY on downloads, or ONLY on an independent editorial homepage, must still
    carry the evidence so every offline guard (jr_pr_guard, g2_guard, firmware_floor_audit) can
    re-verify it later without a live fetch — this is exactly the signal that used to be checked
    ONLY live at admission and so was invisible to the offline per-tick guard, making an
    editorial-home-only candidate re-discovered and re-rejected every tick forever.
    `authored_candidates`, when given, collects each authored candidate object itself.
    Every edge first passes `gate` (default live_evidence_gate, 2026-11-21): FAIL is never written
    (`evidence_check: <why>`), a sibling of the same chip replaces the board, and PASS or UNCERTAIN is written
    with its receipt in the recipe's notes ("Evidence check v4 PASS — …"), the line the tick canary's receipt
    guard reads. Before this the drain wrote "the repo lists X as a supported device" with no check: the guard
    refused every such recipe and Jr closed its own tick PRs after three days.
    Returns (authored_ids, dropped: [{id, reason}]); an evidence refusal also carries the candidate's `github`, so
    the caller can remember it (jr/stage_admit_topics.py)."""
    existing_ids = set(tools.catalogued_firmware_ids()) if existing_ids is None else set(existing_ids)
    gate = gate or live_evidence_gate
    catalog = None
    authored: list[str] = []
    dropped: list[dict] = []
    for s in selected:
        rec = s["record"]
        fid = rec["id"]
        if fid in existing_ids:
            dropped.append({"id": fid, "reason": f"id_already_catalogued: '{fid}' already exists"})
            continue
        catalog = board_alias.atlas_boards(tools.REPO) if catalog is None else catalog
        target, receipt, refusals = gate(rec["board"], _owner_repo(rec["url"]), catalog)
        if target is None:
            why = refusals[0][1].split(": ", 1)[-1] if refusals else "refused"
            dropped.append({"id": fid, "github": s.get("github"), "reason": f"evidence_check: {why}"})
            continue
        if target != rec["board"]:
            if tools.board_soc(target) != tools.board_soc(rec["board"]):
                dropped.append({"id": fid, "github": s.get("github"),
                                "reason": f"chip_family_mismatch: evidence moved the edge to '{target}'"})
                continue
            rec = dict(rec, board=target)
        notes = ({rec["board"]: f"{rec['name']} names this board in its repository (description, README, root "
                                f"platformio.ini or release assets); not verified on hardware. Evidence check {receipt}."}
                 if receipt else None)
        body = s.get("description") or f"{rec['name']} — {rec['category']} firmware for the {rec['board']}."
        result = tools.author_firmware_and_recipes(
            firmware_id=fid, name=rec["name"], url=rec["url"], category=rec["category"],
            boards=[rec["board"]], body=body, capabilities=rec.get("capabilities"),
            maintainer=rec.get("maintainer"),
            stars=s.get("stars"), forks=s.get("forks"), downloads=s.get("download"),
            homepage=s.get("homepage"), today=today, notes=notes,
        )
        if "error" in result:
            dropped.append({"id": fid, "reason": f"author_error: {result['error']}"})
            continue
        guard = tools.run_guard()
        if not guard["ok"]:
            _cleanup(fid)
            tail = guard["output"].splitlines()[-1] if guard["output"] else "guard failed"
            dropped.append({"id": fid, "reason": f"guard_red: {tail}"})
            continue
        existing_ids.add(fid)
        authored.append(fid)
        if authored_candidates is not None:
            authored_candidates.append(s)
    return authored, dropped


def run_drain(fetch_limit: int = PREFILTER_LIMIT, batch_size: int = BATCH_SIZE,
             max_per_category: int = MAX_PER_CATEGORY, fetch_catalog=tools.fetch_launcher_catalog,
             fetch_meta=default_fetch_meta, ledger_path=ledger.DEFAULT_LEDGER_PATH,
             today: str | None = None, resolve_source=None, evidence=None) -> dict:
    """The full drain, end to end. Additive-only: writes new data/firmware/<id>/ +
    data/recipes/<board>__<id>/ dirs and never touches jr-daily
    (agent.py/run.py) or scorer.py's public behavior. Loads jr/ledger.py's proposed-ledger
    (`ledger_path`, injectable for tests) once and threads it through prefilter/score_candidates
    so a candidate already proposed or rejected in an earlier run is skipped before it's ever
    re-authored (deliverable 3) — catalogued-in-main dedup (catalogued_repos/catalogued_tokens)
    continues to cover merged the same way it always has. `resolve_source` (default None, see
    score_candidates' docstring) threads jr/forks.py's fork -> canonical-source resolution
    through — the real `if __name__` run below wires it to a live `gh api` client. `evidence`
    (see score_candidates) is the device-build gate; its skips are reported in `skipped_device`
    and NOT written here (the ledger writes below are TTL-less v1 notes) — the caller remembers
    them with device_evidence.ttl_days, as jr/stage_admit_topics.py does."""
    entries = fetch_catalog()
    catalogued_repos, catalogued_tokens = tools._catalogued_repos_and_tokens()
    ledger_state = ledger.load_ledger(ledger_path)
    prefiltered = prefilter(entries, catalogued_repos, catalogued_tokens, ledger_state=ledger_state)[:fetch_limit]
    scored, skipped = score_candidates(prefiltered, catalogued_repos, catalogued_tokens,
                                       fetch_meta=fetch_meta, ledger_state=ledger_state,
                                       resolve_source=resolve_source, evidence=evidence)
    # Candidates skipped for clearing NONE of the three popularity signals (SPEC-firmware-floor.md):
    # record each "seen" in the ledger so the next run's prefilter skips it before any fetch, and report them.
    skipped_popularity = [s for s in skipped if s.get("reason") == "below-popularity-floor"]
    for s in skipped_popularity:
        ledger.record_seen(s["firmware_id"], s["repo"], path=ledger_path)
    ranked = rank_juicy(scored)
    selected, dropped_cap = cap_categories(ranked, max_per_category=max_per_category, batch_size=batch_size)
    authored_candidates: list[dict] = []
    authored, dropped_guard = author_selected(selected, today=today, authored_candidates=authored_candidates)
    guard = tools.run_guard()
    return {
        "fetched": len(entries),
        "prefiltered": len(prefiltered),
        "scored_clean": len(scored),
        "skipped_scoring": len(skipped),
        "skipped": skipped,           # every skip, for a caller that remembers them (stage_admit_topics)
        "skipped_popularity": skipped_popularity,
        "skipped_device": device_skips(skipped),
        "selected": len(selected),
        "dropped_cap": len(dropped_cap),
        "authored": authored,
        # each authored id -> the GitHub id read by the fetch that produced THAT candidate (never a
        # later fetch of the same name); authored ids are unique, so the key loses nothing
        "repo_ids": {s["record"]["id"]: s["repo_id"] for s in authored_candidates if type(s.get("repo_id")) is int},
        "dropped_guard": dropped_guard,
        "guard": guard,
    }


def _live_resolve_canonical(owner: str, repo: str) -> dict:
    """The real, network-touching lineage resolver wired into a live `run_drain()`:
    jr/forks.resolve_canonical over a fresh `gh api` fetch, covering both a real git fork
    (resolve_source's own behavior, unchanged) and a non-fork CONCEPTUAL port of an
    uncatalogued, more-canonical upstream (the RogueDuck-audit gap forks.py's module docstring
    describes) via `gh search repositories`. `score_candidates`'s `resolve_source` parameter
    contract ((owner, repo) -> {full_name, stars, forks}) is untouched — this is just what the
    live run injects into it now."""
    data = forks.default_api(owner, repo)
    return forks.resolve_canonical(owner, repo, data, forks.default_search, forks.default_api)


if __name__ == "__main__":
    report = run_drain(resolve_source=_live_resolve_canonical)
    print(f"fetched={report['fetched']} prefiltered={report['prefiltered']} "
         f"scored_clean={report['scored_clean']} skipped_scoring={report['skipped_scoring']} "
         f"selected={report['selected']} dropped_cap={report['dropped_cap']}")
    print(f"authored ({len(report['authored'])}): {report['authored']}")
    for d in report["dropped_guard"]:
        print(f"  dropped: {d['id']} — {d['reason']}")
    pop = report.get("skipped_popularity", [])
    print(f"skipped below-popularity-floor ({len(pop)}):")
    for s in pop:
        print(f"  {s['firmware_id']} — stars={s['stars']} forks={s['forks']}")
    print(f"guard ok={report['guard']['ok']}")
