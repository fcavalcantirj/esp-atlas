"""EspAtlas Jr — the GitHub-topics stage: admit new firmware from the topics source
(jr/stage_admit_topics.py).

A small, additive tick stage over jr/author_topics.py's one-shot driver: the SAME deterministic
pipeline the topics source already used for its first admission batch (jr/drain.py run_drain ->
jr/source_topics.py -> jr/scorer.py — no LLM, no new gate) wired to run automatically, a couple of
firmware at a time, every hour, so the catalog keeps growing from topics after the launcher pool
(jr/stage_admit.py) drained (DECISION-LOG.md). Bounded by tick.TOPICS_PER_TICK, independent of the
allocator's A/B split — appended to jr/tick.py's hourly_stages() after admit+boardmap.

run_drain() is a standalone one-shot design (`python3 author_topics.py`) with three gaps a tick
stage can't inherit unfixed, closed here without touching drain.py, tools.py or any gate:

  - run_drain (and the tools.py authoring functions under it) write against tools.REPO — the
    process's OWN checkout, never a caller-supplied root. A tick stage writes into a FRESH
    worktree (ctx.root) so the tick's own guard validates, and jr/publish.py commits, exactly
    what the tick wrote and nothing else. `_rooted_tools` below points every REPO-derived
    tools.py path constant (and board_soc's stale-bound `repo=REPO` default — captured at import
    time, so reassigning tools.REPO alone can't reach it) at ctx.root for the span of one
    run_drain() call, restoring them after — the same target jr/tick.py's guard_env() aims
    scripts/validate.py at via ESP_ATLAS_REPO_ROOT/PYTHONPATH.
  - run_drain never records an authored id as "proposed" in the ledger (its only ledger write is
    ledger.record_seen for below-floor skips) — exactly the gap jr/tick.hydrate_open_pr_ledger
    exists to close for stage_admit's launcher path. Left alone, a topics candidate sitting in an
    unmerged tick PR would be re-discovered and re-authored into a DUPLICATE PR next hour (the
    historical #158/#159 bug). So every id run_drain reports authored is recorded via
    memory.record_proposed — the same call stage_admit.py makes — right after.
  - That same run_drain ledger write — ledger.record_seen for below-floor skips — is a v1, TTL-less
    write: it drops `expires`, which scripts/ledger_guard.py rejects on any "seen" record a PR adds
    or changes. Left alone, every tick that skips a below-floor candidate ships a guard-red PR, auto-
    merge never fires, PRs pile up, and jr/tick.py's >3h-open guard then aborts every later tick (the
    hourly-tick stall this stage exists to prevent). So every skip in run_drain's report
    (`skipped_popularity`) is re-recorded via memory.record_seen — the v2 writer that applies
    SEEN_TTL_DAYS — right after the authored loop; memory._write's transition rules make the
    re-record a safe no-op if the id was already proposed/merged/permanently rejected since.

Dry-run: run_drain has no dry-run mode (it always authors+guards+writes), so dry-run here runs
the SCORING half of the same pipeline directly (drain.prefilter -> score_candidates -> rank_juicy
-> cap_categories, all already root-agnostic — no monkeypatch needed) and stops before authoring:
same contract as stage_admit.run's dry-run, writes nothing.
"""
from __future__ import annotations

import json
import os
import urllib.parse
from contextlib import contextmanager
from pathlib import Path

import derive
import device_evidence
import drain
import ledger
import memory
import pending_prs
import scorer
import source_topics
import stage_admit
import tools
from budget import BudgetExceeded

# Score at most `budget * SCORE_MULTIPLIER` prefiltered candidates per tick. run_drain's own
# fetch_limit (default PREFILTER_LIMIT=120) is NOT bounded by batch_size/max_per_category — those
# only cap the LATER selection step — so left at its default this stage would fetch_meta a
# hundred-odd repos every hour even though it only ever admits `budget`. Keeps the "BOUNDED,
# low-risk" contract on GitHub-call cost, not just on admitted count.
SCORE_MULTIPLIER = 5

_ROOTED_ATTRS = ("REPO", "FIRMWARE_DIR", "BOARDS_DIR", "SOCS_DIR", "MODULES_DIR", "COVERAGE_MD")


def _topic_search(ctx):
    """search(topic, per_page) -> raw GitHub search `items`, routed through ctx.gh (counted by
    the tick's Budget) instead of source_topics.default_search_topic's own uncounted subprocess —
    otherwise the identical query/sort/endpoint."""
    def search(topic, per_page=100):
        query = urllib.parse.quote(f"topic:{topic}", safe=":")
        p = ctx.gh("api", f"search/repositories?q={query}&sort=stars&order=desc&per_page={per_page}")
        if getattr(p, "returncode", 1) != 0:
            return []
        try:
            data = json.loads(getattr(p, "stdout", "") or "{}")
        except json.JSONDecodeError:
            return []
        items = data.get("items") if isinstance(data, dict) else None
        return items if isinstance(items, list) else []
    return search


def _evidence(ctx, raw=None):
    """evidence(owner_repo, ref) for drain.score_candidates: jr/device_evidence.check through the
    tick's counted gh and raw reader (`raw`: tests replace derive.default_raw). When the tick
    cannot afford one full check the candidate is DEFERRED (skipped, not remembered) rather than
    let BudgetExceeded abort run_drain and drop every note this stage made."""
    api = device_evidence.gh_api(ctx.gh)
    counted_raw = ctx.budget.wrap(raw or derive.default_raw, "raw")
    counted_fetch = ctx.budget.wrap(device_evidence.default_fetch, "raw")

    def evidence(owner_repo, ref):
        left = ctx.budget.remaining_calls()
        if left < device_evidence.MAX_CALLS:
            return device_evidence.deferred(f"tick budget low ({left} calls left)")
        return device_evidence.check(owner_repo, api=api, raw=counted_raw, fetch=counted_fetch, ref=ref)
    return evidence


def _device_rejects(skipped) -> dict:
    """{reason key: count} for the device-build evidence gate's skips."""
    out: dict = {}
    for s in drain.device_skips(skipped):
        key = s["reason"].split(":")[0]
        out[key] = out.get(key, 0) + 1
    return out


def _paid_skips(skipped, held_urls) -> list[tuple[str, str]]:
    """(owner/repo, reason) for each skip no other writer remembers: not below the floor (recorded
    seen), not a device-evidence skip (recorded with its own TTL), not a repo an open tick PR holds
    (held, never a decision). A skip without an owner/repo is never recorded (a falsy ledger key is
    corruption)."""
    device = {id(s) for s in drain.device_skips(skipped)}
    out = []
    for s in skipped:
        url = s.get("github") or ""
        if s.get("reason") == "below-popularity-floor" or id(s) in device or url in held_urls:
            continue
        owner_repo = drain._owner_repo(url)
        if owner_repo.count("/") == 1 and all(owner_repo.split("/")):
            out.append((owner_repo, str(s.get("reason") or "skipped")))
    return out


def _refused_edges(dropped_guard) -> list[tuple[str, str]]:
    """(owner/repo, reason) for each candidate the drain's evidence check refused (an evidence_check FAIL, or a
    sibling edge on another chip): a paid, deterministic decision, remembered like stage_admit's launcher path
    does. Unremembered, the same top-ranked refusals took the whole budget every rotation and the clean repos
    ranked below them were never tried (incident 6dc6d10ac1fe-4)."""
    out = []
    for d in dropped_guard:
        key = str(d.get("reason") or "").split(":")[0]
        owner_repo = drain._owner_repo(d.get("github") or "")
        if key in ("evidence_check", "chip_family_mismatch") and owner_repo.count("/") == 1 and all(owner_repo.split("/")):
            out.append((owner_repo, d["reason"]))
    return out


def _review(skipped) -> tuple[list[dict], str]:
    """(StageResult.review, summary suffix) for the gate's needs_review skips: the repos the
    owner must judge, never admitted and never guessed."""
    review = [{"id": s["firmware_id"], "repo": s["repo"], **s["review"]} for s in skipped if s.get("review")]
    return review, "".join(f"; needs owner review: {r['repo']} ({r['kind']}) {r['url']}" for r in review)


@contextmanager
def _rooted_tools(root: Path):
    """Point tools.py's REPO-derived path constants (and board_soc's stale-bound default) at
    `root` for the span of the block, restoring them after — see module docstring."""
    saved = {name: getattr(tools, name) for name in _ROOTED_ATTRS}
    saved_board_soc = tools.board_soc
    saved_env = {k: os.environ.get(k) for k in ("ESP_ATLAS_REPO_ROOT", "PYTHONPATH")}
    tools.REPO = root
    tools.FIRMWARE_DIR = root / "data" / "firmware"
    tools.BOARDS_DIR = root / "data" / "boards"
    tools.SOCS_DIR = root / "data" / "socs"
    tools.MODULES_DIR = root / "data" / "modules"
    tools.COVERAGE_MD = root / "COVERAGE.md"
    tools.board_soc = lambda board_id, repo=root, _orig=saved_board_soc: _orig(board_id, repo=root)
    os.environ["ESP_ATLAS_REPO_ROOT"] = str(root)
    src = str(root / "apps" / "core" / "src")
    os.environ["PYTHONPATH"] = src + (os.pathsep + saved_env["PYTHONPATH"] if saved_env["PYTHONPATH"] else "")
    try:
        yield
    finally:
        for name, val in saved.items():
            setattr(tools, name, val)
        tools.board_soc = saved_board_soc
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _written_paths(root: Path, authored_ids: list[str]) -> list[str]:
    """firmware.md + every recipe.md an authored id wrote, repo-relative to `root` — run_drain's
    report carries only the id, so this mirrors drain._cleanup's own glob-by-suffix technique to
    recover what it wrote, for the tick's commit pathspec (report.TickReport.paths)."""
    paths = []
    for fid in authored_ids:
        fmd = root / "data" / "firmware" / fid / "firmware.md"
        if fmd.exists():
            paths.append(str(fmd.relative_to(root)))
        for rdir in sorted((root / "data" / "recipes").glob(f"*__{fid}")):
            rmd = rdir / "recipe.md"
            if rmd.exists():
                paths.append(str(rmd.relative_to(root)))
    return paths


def _owner_repo_from_firmware_md(path: Path) -> str | None:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("url:") and "github.com/" in line:
            fn = line.split("github.com/", 1)[1].strip().rstrip("/").lower()
            return "/".join(fn.split("/")[:2])
    return None


def _frontmatter(path: Path) -> dict:
    return tools._frontmatter(path) if path.exists() else {}


def _firmware_item(root: Path, fid: str, source: str | None, repo_id: int | None = None) -> dict:
    """The PR-body item for one authored id — the same fields stage_admit's item carries, read
    back from the firmware.md and recipe.md run_drain actually wrote (never invented): a field
    the record does not carry stays None, and jr/report.py omits it or says `unknown`.
    run_drain authors exactly one board per firmware; the first recipe on disk is that one."""
    fm = _frontmatter(root / "data" / "firmware" / fid / "firmware.md")
    rdirs = sorted(d for d in (root / "data" / "recipes").glob(f"*__{fid}") if (d / "recipe.md").exists())
    rc = _frontmatter(rdirs[0] / "recipe.md") if rdirs else {}
    pop = fm.get("popularity") or {}
    cites = next((s.get("url") for s in rc.get("sources") or [] if s.get("url")), None)
    evidence = [f"surfaced by `{source}`"] if source else []
    if cites:
        evidence.append(f"recipe cites {cites}")
    return {"kind": "firmware", "id": fid, "source": source,
            "name": fm.get("name"), "url": fm.get("url"), "repo_id": repo_id,
            "stars": pop.get("stars"), "forks": pop.get("forks"), "license": fm.get("license"),
            "board": rc.get("board"), "chip": rc.get("chip_family"), "recipe": rdirs[0].name if rdirs else None,
            "evidence": "; ".join(evidence) or None,
            "needs_human": False}   # run_drain has no needs-human verdict; nothing on this path flags one


def _tick_topics(ctx, per_tick: int) -> list[str]:
    """This hour's slice of the versioned seed list (jr/source_topics.seed_topics over the
    worktree's own catalog) — at most `per_tick` topics, rotating so every seed topic is searched
    within ceil(N / per_tick) hourly ticks."""
    return source_topics.topics_for_tick(source_topics.seed_topics(ctx.root),
                                         source_topics.hour_index(ctx.now), per_tick)


def _source_by_repo(entries) -> dict:
    """owner/repo (lowercased) -> the candidate's `source` ("topic:X", the seed topic that
    surfaced it), so each admit can be traced back to its topic."""
    out = {}
    for e in entries:
        out.setdefault(_repo_key(e.get("github")), e.get("source"))
    return out


def _repo_key(github: str | None) -> str:
    """owner/repo (lowercased) of a GitHub url, as _owner_repo_from_firmware_md reads it back."""
    fn = (github or "").split("github.com/", 1)[-1].strip().strip("/").lower()
    return "/".join(fn.split("/")[:2])


def _would_write(selected, skipped) -> list[dict]:
    """Dry-run: what run_drain + the ledger notes below would write for this tick's candidates —
    each admit's firmware.md and recipe, its `proposed` record, and every remembered skip."""
    out = []
    for sel in selected:
        rec = sel["record"]
        fid = rec["id"]
        out += [{"path": f"data/firmware/{fid}/firmware.md", "field": "*", "value": fid},
                {"path": f"data/recipes/{rec['board']}__{fid}/recipe.md", "field": "*", "value": rec["board"]},
                {"path": memory.LEDGER_RELPATH, "field": f"by_id.{fid}", "value": "proposed"}]
    out += [{"path": memory.LEDGER_RELPATH, "field": f"by_id.{s['firmware_id']}", "value": "seen (below floor)"}
            for s in skipped if s.get("reason") == "below-popularity-floor"]
    out += [{"path": memory.LEDGER_RELPATH, "field": f"by_id.{s['firmware_id']}",
             "value": f"rejected ({s['reason'].split(':')[0]})"} for s in drain.device_skips(skipped)]
    return out


def _firmware_id(github: str | None) -> str:
    return scorer._slug(scorer._repo_name_from_url(github or ""))


def _without_held(entries: list, pending) -> tuple[list, list]:
    """(the entries no Jr tick PR holds, the holds of the others) — jr/pending_prs.py: an id an open
    tick PR changes, or a closed-unmerged one changed inside the veto TTL, is never authored again,
    even when the ledger never heard of it. The id is the scorer's (slug of the repo name), so a held
    entry is dropped before drain.prefilter and never costs a metadata fetch — unless its PR verified
    the repository's GitHub id: then the fetched id decides (_identity_gated)."""
    keep, held = [], []
    for e in entries:
        hold = pending.hold(_firmware_id(e.get("github")))
        if hold and hold.repo_id is None:
            held.append(hold)
        else:
            keep.append(e)
    return keep, held


def _identity_gated(fetch_meta, pending, late: list):
    """`fetch_meta` that also asks the pending index by the GitHub id it read (pending_prs match():
    id before slug). A held candidate — a held repository renamed upstream, a held slug under another
    id, a held slug whose id is unread — answers as an error, so run_drain never scores it; its hold
    is appended to `late`. Every other meta goes through unchanged: its id travels WITH the candidate
    that fetch produced (drain's report `repo_ids`), never through state shared by canonical name — a
    later fetch of the same name, another repository now living there, cannot rewrite it."""
    def fetch(github):
        meta = fetch_meta(github)
        rid = meta.get("id") if isinstance(meta, dict) else None
        hold = pending.match(_firmware_id(github), rid)
        if hold:
            late.append((github.strip(), hold))
            return {"error": f"{hold.reason}: {hold.note}"}
        return meta
    return fetch


def _held_lines(held: list) -> list[str]:
    return [f"{h.firmware}: {h.reason} ({h.note})" for h in held]


def _count_held(rejects: dict, held: list) -> dict:
    for h in held:
        rejects[h.reason] = rejects.get(h.reason, 0) + 1
    return rejects


def run(ctx, budget: int, raw=None):
    """The topics stage for jr/tick.py: admits AT MOST `budget` firmware from the GitHub-topics
    source in one tick, via jr/drain.run_drain — the same author+guard+ledger pipeline
    jr/author_topics.py's one-shot run used. Searches only this hour's tick.TOPICS_PER_TICK
    topics of the rotating seed list (_tick_topics). Every candidate must show device-build
    evidence (jr/device_evidence.py) before it is authored; one without is remembered rejected
    for device_evidence.ttl_days. Returns a tick.StageResult, same shape as stage_admit.run's,
    its summary naming the rotated topics and each admit's seed topic."""
    import tick
    today = ctx.now.strftime("%Y-%m-%d")
    search = _topic_search(ctx)
    topics = _tick_topics(ctx, tick.TOPICS_PER_TICK)
    topics_txt = f"topics=v{source_topics.SEED_VERSION}:{','.join(topics)}"
    try:
        entries = source_topics.fetch_topic_repos(topics, search=search)
    except BudgetExceeded as e:
        return tick.StageResult("admit_topics", paths=[], summary=f"stopped: {e}", admitted=0, rejects={})
    except Exception as e:  # noqa: BLE001 — a blind stage writes nothing, flags a human
        return tick.StageResult("admit_topics", paths=[], summary=f"topics source unreadable: {type(e).__name__}: {str(e)[:120]}",
                                admitted=0, rejects={}, needs_human=True)

    pending = pending_prs.of(ctx)
    entries, held = _without_held(entries, pending)
    fetch_limit = budget * SCORE_MULTIPLIER
    evidence = _evidence(ctx, raw)
    late = []
    gate = lambda fetch: _identity_gated(fetch, pending, late)   # noqa: E731

    if ctx.dry_run:
        catalogued_repos, catalogued_tokens = tools._catalogued_repos_and_tokens(ctx.root / "data" / "firmware")
        led = ledger.load_ledger(ctx.ledger_path)
        prefiltered = drain.prefilter(entries, catalogued_repos, catalogued_tokens, ledger_state=led)[:fetch_limit]
        fetch_meta = gate(ctx.budget.wrap(drain.default_fetch_meta, "gh"))
        try:
            scored, skipped = drain.score_candidates(prefiltered, catalogued_repos, catalogued_tokens,
                                                      fetch_meta=fetch_meta, ledger_state=led,
                                                      resolve_source=lambda owner, repo: {},
                                                      evidence=evidence)
        except BudgetExceeded as e:
            return tick.StageResult("admit_topics", paths=[], summary=f"stopped: {e}", admitted=0, rejects={})
        late_urls = {url for url, _hold in late}
        skipped = [s for s in skipped if s.get("github") not in late_urls]
        held += [h for _url, h in late]
        selected, _dropped_cap = drain.cap_categories(drain.rank_juicy(scored), max_per_category=budget, batch_size=budget)
        lines = _held_lines(held) + [f"{s['record']['id']}: would admit" for s in selected]
        review, review_txt = _review(skipped)
        summary = f"{topics_txt} " + ("; ".join(lines) if lines else "no candidates") + review_txt
        rejects = _device_rejects(skipped)
        if len(skipped) > sum(rejects.values()):
            rejects["skipped_scoring"] = len(skipped) - sum(rejects.values())
        _count_held(rejects, held)
        would_write = _would_write(selected, skipped)
        return tick.StageResult("admit_topics", paths=[], summary=summary, admitted=0, rejects=rejects, review=review,
                                would_write=would_write)

    fetch_meta = gate(ctx.budget.wrap(drain.default_fetch_meta, "gh"))
    try:
        with _rooted_tools(ctx.root):
            report = drain.run_drain(
                fetch_limit=fetch_limit,
                batch_size=budget,
                max_per_category=budget,
                fetch_catalog=lambda: entries,
                fetch_meta=fetch_meta,
                ledger_path=ctx.ledger_path,
                today=today,
                resolve_source=lambda owner, repo: {},
                evidence=evidence,
            )
    except BudgetExceeded as e:
        return tick.StageResult("admit_topics", paths=[], summary=f"stopped: {e}", admitted=0, rejects={})

    authored, repo_ids = report["authored"], report["repo_ids"]
    paths = _written_paths(ctx.root, authored)
    source_of = _source_by_repo(entries)
    items = []
    for fid in authored:
        fmd = ctx.root / "data" / "firmware" / fid / "firmware.md"
        owner_repo = _owner_repo_from_firmware_md(fmd) if fmd.exists() else None
        if owner_repo:
            memory.record_proposed(fid, owner_repo, repo_id=repo_ids.get(fid), path=ctx.ledger_path, now=ctx.now)
        items.append(_firmware_item(ctx.root, fid, source_of.get(owner_repo), repo_ids.get(fid)))

    # run_drain's only ledger write for below-floor skips is ledger.record_seen (jr/ledger.py) —
    # a v1, TTL-less write that scripts/ledger_guard.py rejects (a "seen" record with no
    # `expires`). Re-record each through memory.record_seen, the v2 writer that applies
    # SEEN_TTL_DAYS, so the ledger this stage ships always carries an `expires` on every "seen"
    # entry. memory._write's transition rules make this safe: it never downgrades a
    # merged/proposed/permanent-rejection record that ledger.record_seen already wrote.
    for s in report["skipped_popularity"]:
        memory.record_seen(s["firmware_id"], s["repo"], path=ctx.ledger_path, now=ctx.now)

    # Device-build evidence skips (no ESP target, or only an ambiguous one for the owner to
    # review): remembered as a TTL'd rejection, so the next ticks do not re-fetch them.
    for s in report["skipped_device"]:
        memory.record_rejected(s["firmware_id"], s["repo"], s["reason"],
                               ttl_days=device_evidence.ttl_days(s["reason"]), path=ctx.ledger_path, now=ctx.now)

    # Every other paid skip (a scorer skip, an unreadable repo, an id the ledger holds) and every
    # evidence refusal is remembered too, so the next tick's prefilter walks past it to the next
    # repos of the same search (SPEC-espatlas-jr.md §3b "The GitHub-topics source remembers every paid decision").
    for owner_repo, reason in (_paid_skips(report["skipped"], {url for url, _hold in late})
                               + _refused_edges(report["dropped_guard"])):
        key = reason.split(":")[0]
        memory.record_rejected(stage_admit.repo_note_key(owner_repo), owner_repo, reason,
                               ttl_days=stage_admit.REJECT_TTLS.get(key, memory.SEEN_TTL_DAYS),
                               path=ctx.ledger_path, now=ctx.now)

    held += [h for _url, h in late]                  # answered as errors: run_drain counted them as scoring skips
    rejects = _count_held(_device_rejects(report["skipped_device"]), held)
    if report["skipped_popularity"]:
        rejects["below_floor"] = len(report["skipped_popularity"])
    other_skipped = (report["skipped_scoring"] - len(report["skipped_popularity"]) - len(report["skipped_device"])
                     - len(late))
    if other_skipped > 0:
        rejects["skipped_scoring"] = other_skipped
    if report["dropped_cap"]:
        rejects["dropped_cap"] = report["dropped_cap"]
    if report["dropped_guard"]:
        rejects["guard_red"] = len(report["dropped_guard"])

    summary = (f"{topics_txt} fetched={report['fetched']} prefiltered={report['prefiltered']} "
              f"scored_clean={report['scored_clean']} authored={len(authored)}")
    if items:
        summary += "; " + ", ".join(f"{it['id']}<-{it['source'] or 'topic:?'}" for it in items)
    if held:
        summary += "; " + "; ".join(_held_lines(held))
    if report["dropped_guard"]:
        summary += "; " + "; ".join(f"{d['id']}: {d['reason']}" for d in report["dropped_guard"])
    if not report["guard"].get("ok"):
        summary += f"; final guard red: {(report['guard'].get('output') or '')[-160:]}"
    review, review_txt = _review(report["skipped_device"])

    return tick.StageResult("admit_topics", paths=paths, summary=summary + review_txt, admitted=len(authored),
                            rejects=rejects, items=items, review=review)
