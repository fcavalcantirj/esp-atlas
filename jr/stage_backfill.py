"""EspAtlas Jr — Track A (finite backfill) tick stage. SPEC-data-completion.md.

Track A per the allocation law is the FINITE backfill: fill missing, cited board fields
(First-Flash download_mode/usb_serial, getting-started, …) so the finite ground climbs
toward 100% — the only work that moves the boards-completion gauge.

This wraps board_backfill.backfill_board over the Espressif worklist, writing grounded
fields INTO THE WORKTREE (ctx.root) and returning a tick.StageResult. It never opens its
own PR — the tick opens the single PR from every stage's paths (board_backfill.py's own
main()/open_backfill_pr() is the standalone manual lane; the stage reuses only its pure
per-board writer).

Budget = boards ATTEMPTED, taken from the worklist: the boards still missing a published field,
read from the records alone before any fetch. A board on which every source failed (status
"skipped") is cooled down for board_cooldown.COOLDOWN_DAYS (jr/board_cooldown.json, shipped with
the tick): while cooling it is off the worklist, so the budget moves to boards that can still be filled.
The summary's "cooling N" counts every board needing work that is off the worklist for a cooldown (before
2026-12-05 it counted only the cooling boards the walk passed before the budget ran out). Each skip line names its per-field
reasons, vendor/manifest/boards_txt (no_pattern_match, field_absent, doc_unreachable,
no_manifest, no_board_key, corroboration_only, conflicts, needs_review).

The PlatformIO manifest and boards.txt are corroboration only (owner mandate G3,
jr/board_corroboration.py): every board line carries what they said, with their pinned citations.
A board whose vendor usb_serial conflicts with them is not written; the stage flags needs_human
(auto-merge withheld) and cools the board down so the same conflict is not re-flagged hourly.

Dry-run (ctx.dry_run): every board is grounded exactly as for real, but no board.md and no
cooldown is written; each would-be write is returned in StageResult.would_write instead
(`{"path", "field", "value"}`), so the tick report shows what a real run would do.
"""
from __future__ import annotations

import board_backfill
import board_cooldown
import board_corroboration
import platformio_link

DEFAULT_BUDGET = 4
CALLS_PER_BOARD = 4        # the vendor user guide + its field-source page + the PlatformIO manifest + boards.txt
SECONDS_PER_BOARD = 30.0   # up to four fetches (boards.txt is ~3 MB) + parse
# Skips where every source was actually tried and failed, or the board's usb_serial conflicts with
# a pinned toolchain source (re-fetching cannot change that; a human resolves it). A no-soc skip
# fetched nothing: it is fixed by editing the record, so it must not wait out a cooldown.
COOLDOWN_REASONS = ("doc-unreachable", "nothing-groundable", "needs-review")
# What the stage writes: only the fields the trusted `claims` check re-derives before jr-data-merge merges a
# backfill PR (scripts/check_claims.BACKFILL_FIELDS, owner-only). `images` waited for its own adversarial suite (written
# here before it, it turned every backfill PR red by construction: incident 0a6272058890, PR #2146); since 2026-12-04
# it is the cited-page photo resolver's (jr/test_vendor_images_photo.py), and a person adds it to jr/gated_fields.json.
PUBLISHED_FIELDS = ("download_mode", "usb_serial", "getting_started", "images", "dimensions_mm")
# The board -> PlatformIO definition links (2026-12-16, SPEC-board-backfill-vendors "Amendment 2026-12-16"): written
# by the linker (jr/platformio_link.py), never by a vendor page, and re-derived by the same gate on main's catalog. At
# most LINK_PER_TICK boards a tick, and only in the room the tick's vendor fields leave under FIELDS_PER_PR, the most
# jr-data-merge takes in one backfill PR (scripts/data_merge.MAX_FIELDS_PER_PR; a test pins the two equal). A link past
# that room waits for the next tick, so a link never stalls the PR it rides in (review BLOCK of #2901).
LINKED_FIELD = platformio_link.FIELD
LINK_PER_TICK = 4
FIELDS_PER_PR = 12


def run(ctx, budget: int = DEFAULT_BUDGET, fetch=None, link_get=None):
    """`link_get` fetches the registry's release tarballs (the hourly tick passes platformio_link._get); without it the
    stage links nothing, so a test that only fakes vendor pages never reaches the network."""
    import tick
    today = ctx.now.strftime("%Y-%m-%d")
    fetch = ctx.budget.wrap(fetch or board_backfill.default_fetch, "https")
    data_root = ctx.root / "data"
    boards_dir = data_root / "boards"
    # The links are PLANNED first, on the catalog as this tick found it: main's records, the evidence the trusted gate
    # re-derives them on. A citation a vendor write below adds is not main's yet, so it never makes a link.
    links, link_lines, link_open = _plan_links(ctx, data_root, link_get)

    # Feed EVERY board whose brand has a REGISTERED vendor doc resolver — not just Espressif.
    # The tick must cover all vendors board_backfill knows how to ground (Espressif, m5stack,
    # …); the old espressif-only glob left every other vendor's coverage stuck at 0. A brand
    # with no registered resolver is left out entirely (backfill_board would skip it anyway).
    # Sort by the repo-relative path string so the order is stable across ticks and the
    # hour-rotation below stays deterministic.
    boards = sorted(
        (p for brand in board_backfill.VENDOR_DOC_RESOLVERS
         for p in (boards_dir / brand).glob("*/board.md")),
        key=lambda p: str(p.relative_to(ctx.root)),
    )
    cooldown_path = ctx.root / board_cooldown.RELPATH
    cooldown = board_cooldown.load(cooldown_path)
    # The WORKLIST first, from the records alone (no fetch): the boards still missing a published field, cooling
    # ones left out (every source failed for them recently). Rotating over every board instead let the start fall in
    # a run of complete boards, which cost nothing, so the tick walked on to the same first boards needing work hour
    # after hour (2026-12-05 03Z-07Z: one pair, 0 filled), and a tick's cooldown, shipped in its own still-open tick
    # PR, never protected the next tick.
    worklist, cooling = [], 0
    for path in boards:
        if not _needs_work(path):
            continue
        if _is_cooling(cooldown, path, data_root, ctx.now):
            cooling += 1
            continue
        worklist.append(path)
    # ROTATE the start each tick so the worklist ADVANCES instead of re-hitting the same
    # first-N boards every hour. Deterministic + stateless — no skip-cache file, so no churny
    # cache-only PRs. Consecutive hourly ticks cover disjoint windows of the worklist: full coverage
    # every ceil(N/budget) ticks; a genuinely un-groundable board is retried only once per cycle.
    n = len(worklist)
    if n:
        hour_index = ctx.now.toordinal() * 24 + ctx.now.hour
        start = (hour_index * max(1, budget)) % n
        worklist = worklist[start:] + worklist[:start]

    paths, would_write, lines, filled, skipped, attempted, cooled = [], [], [], 0, 0, 0, 0
    vendor_fields = 0
    needs_human = False
    for path in worklist:
        if attempted >= budget:
            break
        if ctx.budget.remaining_calls() < CALLS_PER_BOARD or ctx.budget.remaining_seconds() < SECONDS_PER_BOARD:
            lines.append(f"stopped: tick budget low ({ctx.budget.remaining_calls()} calls left)")
            break
        entry = board_backfill.backfill_board(path, data_root, fetch, today, write=not ctx.dry_run,
                                              fields=PUBLISHED_FIELDS)
        status = entry["status"]
        if status == "complete":
            continue  # the pre-pass and the writer agree on this (test_stage_backfill); never counted
        attempted += 1
        if status == "backfilled":
            rel = str(path.relative_to(ctx.root))
            if ctx.dry_run:
                values = entry.get("values") or {}
                would_write += [{"path": rel, "field": f, "value": values.get(f)} for f in entry["written"]]
            else:
                paths.append(rel)
            filled += 1
            vendor_fields += len(entry["written"])
            note = f"{entry['board_id']}: {'would ' if ctx.dry_run else ''}+{'+'.join(entry['written'])}"
            if entry.get("omitted"):
                note += f" (omitted {','.join(entry['omitted'])})"
            lines.append(_with_corroboration(note, entry))
        else:
            skipped += 1
            lines.append(_with_corroboration(_skip_line(entry), entry))
        if entry.get("needs_review"):
            needs_human = True
        if entry.get("needs_review") or entry.get("reason") in COOLDOWN_REASONS:
            reason = entry.get("reason") or "needs-review"
            board_cooldown.record(cooldown, path.parent.name, reason,
                                  entry.get("field_reasons") or {}, now=ctx.now, url=entry.get("url"))
            if ctx.dry_run:
                would_write.append({"path": board_cooldown.RELPATH, "field": f"by_board.{path.parent.name}",
                                    "value": reason})
            cooled += 1

    linked = 0
    room = max(0, FIELDS_PER_PR - vendor_fields)
    held = len(links) - min(len(links), room)
    for path, entries, urls in links[:room]:
        rel = str(path.relative_to(ctx.root))
        if ctx.dry_run:
            would_write.append({"path": rel, "field": LINKED_FIELD, "value": entries})
            linked += 1
            continue
        try:
            if platformio_link.write_definitions(path, entries, urls, today):
                linked += 1
                if rel not in paths:
                    paths.append(rel)
        except ValueError as e:
            link_lines.append(f"{path.parent.name}: link refused ({e})")
    if link_open:
        link_lines.insert(0, f"{'would link' if ctx.dry_run else 'linked'} {linked} of {link_open} board(s) to their "
                             "PlatformIO definitions"
                             + (f", held {held} for the next tick: {vendor_fields} vendor field(s) of the {FIELDS_PER_PR} "
                                "a backfill PR may carry" if held else ""))

    if cooled and not ctx.dry_run:
        board_cooldown.save(cooldown, cooldown_path, now=ctx.now)
        paths.append(board_cooldown.RELPATH)

    verb = "would backfill" if ctx.dry_run else "backfilled"
    summary = f"{verb} {filled}, skipped {skipped}"
    if cooled:
        summary += f", {'would cool' if ctx.dry_run else 'cooled'} {cooled} for {board_cooldown.COOLDOWN_DAYS}d"
    if cooling:
        summary += f", cooling {cooling}"
    if lines or link_lines:
        summary += " · " + "; ".join(lines + link_lines)
    return tick.StageResult("backfill", paths=paths, summary=summary, needs_human=needs_human,
                            would_write=would_write, produced=0 if ctx.dry_run else filled + linked,
                            counts={"filled": filled, "skipped": skipped, "cooled": cooled, "cooling": cooling,
                                    "linked": linked})


def _plan_links(ctx, data_root, get) -> tuple[list, list, int]:
    """([(board.md path, entries, manifest urls)] for at most LINK_PER_TICK boards the linker links and that carry no
    definitions yet, in board-id order; summary lines; how many such boards there are). One tarball per lineage."""
    if get is None:
        return [], [], 0
    if ctx.budget.remaining_calls() < len(platformio_link.LINEAGES):
        return [], [f"link: tick budget low ({ctx.budget.remaining_calls()} calls left)"], 0
    try:
        manifests, _sources = platformio_link.fetch(ctx.budget.wrap(get, "https"))
    except platformio_link.Unreadable as e:
        return [], [f"link: registry manifests unreadable ({e})"], 0
    catalog = platformio_link.catalog_boards(data_root)
    found, _refusals = platformio_link.plan(catalog, manifests)
    todo = []
    for bid, ids in sorted(found.items()):
        fm, _ = board_backfill.parse_frontmatter(catalog[bid]["path"])
        if LINKED_FIELD not in fm:
            todo.append((catalog[bid]["path"], *platformio_link.entries_for(ids, manifests)))
    return todo[:LINK_PER_TICK], [], len(todo)


def _needs_work(path) -> bool:
    """Whether backfill_board would find a published field missing on this board: its "complete" test, read from the
    record alone (no fetch)."""
    fm, _ = board_backfill.parse_frontmatter(path)
    brand = fm.get("brand") or path.parent.parent.name
    return any(f in PUBLISHED_FIELDS for f in board_backfill._missing_fields(fm, brand))


def _is_cooling(cooldown: dict, path, data_root, now) -> bool:
    """A board cooled because its vendor resolver had NO doc URL for it fetched no vendor doc: like
    a no-soc skip, it is fixed by an edit (mapping it), so its cooldown lifts once the resolver
    yields a URL. Any other cooled board waits out its cooldown."""
    board_id = path.parent.name
    if not board_cooldown.is_cooling(cooldown, board_id, now):
        return False
    rec = cooldown["by_board"][board_id]
    if rec.get("reason") != "doc-unreachable" or rec.get("url"):
        return True
    return not _doc_candidates(path, data_root)


def _doc_candidates(path, data_root) -> list[str]:
    """The vendor doc URLs board_backfill.backfill_board would try for this board: its vendor doc resolver's,
    then its brand's field sources' (jr/vendor_extractors) for the fields it is missing."""
    fm, _ = board_backfill.parse_frontmatter(path)
    brand = fm.get("brand") or path.parent.parent.name
    resolver = board_backfill.VENDOR_DOC_RESOLVERS.get(brand)
    soc = board_backfill.resolve_soc(fm, data_root) if resolver else None
    if not soc:
        return []
    missing = board_backfill._missing_fields(fm, brand)
    sourced = [u for field, src in board_backfill.FIELD_SOURCES.get(brand, {}).items() if field in missing
               for u in src.candidates(fm)]
    return resolver(fm.get("id") or path.parent.name, soc) + sourced


def _with_corroboration(line: str, entry: dict) -> str:
    """The board's line plus what the toolchain sources said, each with its citation."""
    notes = board_corroboration.describe(entry.get("corroboration") or {})
    return f"{line} · {' · '.join(notes)}" if notes else line


def _skip_line(entry: dict) -> str:
    """`<board>: skip <reason> [field=vendor/manifest/boards_txt, ...]` — why each missing field
    stayed empty."""
    line = f"{entry['board_id']}: skip {entry.get('reason', '')}"
    reasons = entry.get("field_reasons") or {}
    if reasons:
        parts = [f"{field}={'/'.join(by_source.values())}" for field, by_source in reasons.items()]
        line += f" [{', '.join(parts)}]"
    return line
