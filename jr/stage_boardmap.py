"""EspAtlas Jr — Track B stage: map every cited board of a firmware as a recipe (jr/stage_boardmap.py).

Phase 4 (PLAN §4 "G1 backfill runs as Track B units, most under-mapped first"). One unit = one
firmware: read what its repo declares (jr/derive), resolve each signal to a catalogued board
(jr/board_alias, against the tree being written), write the missing recipes with their
citations (jr/writers), widen the firmware's `socs` by the added chips the receipt guard's own
E3 check accepts — one `field: socs` row per chip, a build-file line PlatformIO resolves
(jr/widening_proof; a chip only a release page, manifest or workflow names stays in
signals.json, the record untouched; an unreadable upstream widens nothing this tick and marks
signals.json `widening_retry`, which the selector honours despite fresh_days; a chip waiting on that mark keeps it
until the gate gives it a verdict or a complete read no longer names it) — and
persist the raw signals next to the record as `data/firmware/<id>/signals.json` so the G1
audit can run offline in CI.

Selection is deterministic: a measured under-map first (persisted signals whose declared
boards still lack recipes), then fewest recipes, then oldest signals, then id; a firmware whose
signals.json is younger than `fresh_days` is skipped (its repo was read recently). A
signals.json with errors > 0 and no signals (a failed or degraded read) counts as unmeasured.
`budget` firmware per run.

Budget: every GitHub API call goes through the tick's wrapped `gh` and every raw fetch through
a wrapped `raw`, so each call is charged exactly once, as it happens. The stage stops BEFORE a
firmware it cannot afford; if the budget runs out mid-derivation (reads only — nothing is
written until derive returns) that firmware is skipped and what earlier firmware wrote is kept.

Honesty about reads: derive() reports the endpoints it could not reach. A read that hit
unavailable endpoints and saw nothing is not persisted (the firmware stays unmeasured and is
retried next run); a read that hit unavailable endpoints and came back narrower than the
persisted signals keeps the previous file. One firmware's failure never kills the stage: it is
counted, reported, and the tick's PR is flagged needs_human.

Additive, with one exception: recipes are created, `socs` only widened, signals.json replaced, and a
recipe Jr itself wrote is retracted only on positive evidence (jr/self_correct.py).
A dry run reads the network (charged) but writes nothing. Until the Phase 6 cutover this stage
is driven by hand — `python3 jr/tick.py --track B --budget 3` — and its PRs are human-merged.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import autoreview
import board_alias
import derive
import memory
import pending_prs
import review_routing
import self_correct
import tools
import widening_proof
import writers
from budget import BudgetExceeded

DEFAULT_BUDGET = 3
FRESH_DAYS = 7
DERIVE_CALLS = 30                # derive's share of one firmware's calls
CALLS_PER_FIRMWARE = 35          # one firmware's cap: derive's share + README + widening check; the tick must afford it
SECONDS_PER_FIRMWARE = 60.0      # a derivation's worst case; the tick budget must afford it
WIDENING_RETRY = "widening_retry"   # signals.json: {day, chips} a widening could not check; picked despite FRESH_DAYS

_GH = re.compile(r"^https?://github\.com/([^/\s]+)/([^/\s#?]+)")


def owner_repo_of(url: str) -> str | None:
    m = _GH.match((url or "").strip())
    if not m:
        return None
    return f"{m.group(1)}/{m.group(2).removesuffix('.git')}"


def _load_json(path: Path) -> dict | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _measured_signals(path: Path) -> dict | None:
    """Persisted signals, or None when absent or unreadable. A file with errors > 0 and no
    signals (a failed or degraded read) counts as unmeasured."""
    doc = _load_json(path)
    if doc and int(doc.get("errors") or 0) > 0 and not doc.get("signals"):
        return None
    return doc


def _doc_age(doc: dict | None, now: datetime) -> float | None:
    if not doc:
        return None
    try:
        dt = datetime.strptime(doc.get("fetched"), "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None
    return (now - dt).total_seconds() / 86400


def _age_days(signals_json: Path, now: datetime) -> float | None:
    return _doc_age(_measured_signals(signals_json), now)


def select_firmware(root: Path, budget: int, now: datetime, fresh_days: int = FRESH_DAYS) -> list[str]:
    """Most under-mapped first: (-missing, recipe count, -signals age, id), where missing is
    the resolved boards that still lack a recipe: the persisted ones plus the persisted signals
    re-resolved against today's catalog (zero calls), so a board catalogued after the fetch counts.
    Skips GitHub-less records and records whose signals were fetched < fresh_days ago, unless a socs widening
    of theirs is waiting for a retry (WIDENING_RETRY: the check could not read upstream)."""
    catalog = board_alias.atlas_boards(root)
    cands = []
    for fmd in sorted((root / "data" / "firmware").glob("*/firmware.md")):
        fm = tools._frontmatter(fmd)
        fid = fm.get("id") or fmd.parent.name
        if not owner_repo_of(fm.get("url", "")):
            continue
        doc = _measured_signals(fmd.parent / "signals.json")
        age = _doc_age(doc, now)
        if age is not None and age < fresh_days and not doc.get(WIDENING_RETRY):
            continue
        n_recipes = len(list((root / "data" / "recipes").glob(f"*__{fid}")))
        boards = set(((doc or {}).get("resolved") or {}).get("boards") or [])
        if doc and doc.get("signals"):
            boards |= set(derive.resolve(doc, boards=catalog)["boards"])
        removed = writers.removed_recipes(fid, root) or set()     # unreadable: counted, plan_recipes refuses
        missing = sum(1 for b in boards
                      if not (root / "data" / "recipes" / f"{b}__{fid}" / "recipe.md").exists()
                      and f"data/recipes/{b}__{fid}/recipe.md" not in removed)
        cands.append((-missing, n_recipes, -(age if age is not None else 10**6), fid))
    cands.sort()
    return [fid for _, _, _, fid in cands[:budget]]


def refusal_kind(why: str) -> str:
    """The kind of one refused edge, from the reason jr/writers.plan_recipes gave it: the stage's reject count
    and its line both use it (SPEC-jr-review-routing.md §7). `refused` for a reason no writer gives today."""
    if why.startswith("evidence check"):
        return "evidence_check"
    if "disagrees with the board's" in why:
        return "chip_clash"
    if why.startswith("removed by a person"):
        return "removed_by_person"
    if why.startswith("edge override") and "unreadable" in why:
        return "override_unreadable"
    if why == "board has no catalogued soc":
        return "no_soc"
    return "refused"


def _soc_proof_urls(soc: str, res: dict, refused: set[str], board_soc) -> list[str]:
    """The pages that may prove `soc`: every signal of every accepted board with that chip, then
    every chip-only signal for it. Distinct, best rank first (the receipt guard picks among them)."""
    sigs = [s for b, ss in res["boards"].items() if b not in refused and board_soc(b) == soc for s in ss]
    sigs += res["socs"].get(soc) or []
    ordered = sorted(sigs, key=lambda s: (s["rank"], s["token"]))
    return list(dict.fromkeys(u for u in map(writers.evidence_url, ordered) if u))


class _CallCap:
    """Every read map_one makes for one firmware, against its max_calls: derive stops itself at its share
    (`counted`), the README and the socs widening check are refused any read past the cap (`capped`:
    widening_proof.CallCapSpent; no README, nothing widened, retried at the next FRESH_DAYS turn)."""

    def __init__(self, max_calls: int):
        self.max_calls, self.n = max_calls, 0

    def counted(self, fn):
        def call(*args):
            self.n += 1
            return fn(*args)
        return call

    def capped(self, fn):
        def call(*args):
            if self.n >= self.max_calls:
                raise widening_proof.CallCapSpent(f"{self.n} of max_calls {self.max_calls} used")
            self.n += 1
            return fn(*args)
        return call


def map_one(fid: str, *, root: Path, api, raw, today: str, dry_run: bool = False,
            max_calls: int = CALLS_PER_FIRMWARE, retract_limit: int = 0, head=lambda: None, raw_bytes=None,
            check_time=lambda: None) -> dict:
    """Derive → resolve (against `root`'s boards) → write recipes → widen socs → persist signals
    for one firmware. Returns {"paths": [...], "written": [...], "existing": [...], "refused": [...],
    "socs_added": [...], "signals": n, "unresolved": n, "calls": n, "errors": n, "notes": [...]}
    plus "failed": True when the read hit unavailable endpoints and saw nothing (nothing persisted).
    `raw_bytes` is the receipt guard's byte reader for the socs widening check (jr/widening_proof). `max_calls` caps
    every read made for this firmware: derive's (at most DERIVE_CALLS of them), the README's and the widening
    check's (_CallCap). `check_time` raises BudgetExceeded once the tick's time is spent: the widening check asks it
    before each guard evaluation."""
    calls = _CallCap(max_calls)
    capped_api, capped_bytes = calls.capped(api), calls.capped(raw_bytes or widening_proof.default_raw_bytes)
    api, raw = calls.counted(api), calls.counted(raw)
    fmd = root / "data" / "firmware" / fid / "firmware.md"
    fm = tools._frontmatter(fmd)
    owner_repo = owner_repo_of(fm.get("url", ""))
    board_soc = lambda b: tools.board_soc(b, repo=root)  # noqa: E731
    cap = autoreview.Capture(api, raw)            # the evidence gate reads what derive read (§7)
    d = derive.derive(owner_repo, api=cap.api, raw=cap.raw, max_calls=min(max_calls, DERIVE_CALLS), today=today)
    catalog = board_alias.atlas_boards(root)
    res = derive.resolve(d, boards=catalog)
    kinds: dict = {}
    for s in d["signals"]:
        kinds[s.get("kind") or "?"] = kinds.get(s.get("kind") or "?", 0) + 1
    out = {"paths": [], "written": [], "existing": [], "refused": [], "socs_added": [],
           "signals": len(d["signals"]), "unresolved": len(res["unresolved"]), "calls": d["calls"],
           "errors": int(d.get("errors") or 0), "notes": list(d["notes"]), "kinds": kinds, "ref": d.get("ref")}
    if out["errors"] and not d["signals"]:
        out["failed"] = True
        out["notes"].append(f"read failed ({out['errors']} unavailable endpoint(s)), nothing persisted")
        return out
    sig_path = fmd.parent / "signals.json"
    old = _load_json(sig_path)
    picks, retract_notes = ([], []) if out["errors"] else self_correct.plan(fid, res, root)
    out["notes"] += retract_notes
    out["retracted"] = []
    if len(picks) > retract_limit:
        if picks:
            out["notes"].append(f"retraction deferred: {len(picks)} recipe(s), {retract_limit} left this tick")
        picks = []
    evidence = cap.evidence(owner_repo, cap.readme(owner_repo, api=capped_api)) if res["boards"] else None
    prove = lambda cands: widening_proof.provable(fmd, cands, today, catalog=catalog, api=capped_api,  # noqa: E731
                                                  raw_bytes=capped_bytes, check_time=check_time)
    if dry_run:
        out["would_retract"] = [p["recipe"] for p in picks]
        return _would_map(out, fid, fm, res, root=root, board_soc=board_soc, fmd=fmd, sig_path=sig_path, old=old,
                          evidence=evidence, catalog=catalog, prove=prove, today=today, d=d)
    if picks:
        base = head()
        if self_correct.valid_base(base):
            out["paths"] += self_correct.apply(fid, owner_repo, picks, root, today, base)
            out["retracted"] = [p["recipe"] for p in picks]
        else:
            out["notes"].append("retraction deferred: no base commit to record")
    w = writers.write_recipes(fid, fm.get("url", ""), res, root=root, today=today, board_soc=board_soc,
                              evidence=evidence, catalog=catalog)
    out.update(written=w["written"], existing=w["existing"], refused=w["refused"])
    out["paths"] += w["paths"]
    # socs: widen by the added chips the receipt guard accepts, one build-file line each
    retry, rechecked = [], []
    try:
        chips, urls, retry, rechecked = _widening(fm, w["socs"], w["refused"], res, board_soc, prove, out["notes"])
        if chips and writers.merge_socs(fmd, chips, urls, today):
            out["socs_added"] = chips
            out["paths"].append(str(fmd.relative_to(root)))
    except ValueError as e:
        out["notes"].append(f"socs not widened: {str(e)[:160]}")
    # signals.json: the evidence the G1 audit reads offline
    doc, kept = _signals_json(d, res, old, fm, today, retry, rechecked)
    if retry:      # without the mark, fresh signals would hide the firmware from the selector for FRESH_DAYS
        out["notes"].append("signals marked for retry: the socs widening is retried next tick")
    if kept:
        old_boards = set(((old or {}).get("resolved") or {}).get("boards") or [])
        out["notes"].append(f"degraded read ({out['errors']} unavailable endpoint(s), "
                            f"{len(old_boards)} -> {len(res['boards'])} boards): previous signals kept")
    if doc is not None:
        sig_path.write_text(json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        out["paths"].append(str(sig_path.relative_to(root)))
    return out


def _widening(fm: dict, socs: list, refused_pairs: list, res: dict, board_soc, prove,
              notes: list) -> tuple[list, list, list, list]:
    """(the chips to add, one proving page each, the chips retried next tick, the chips the gate gave a verdict):
    of the chips the firmware would gain, those the receipt guard accepts (`prove`, jr/widening_proof.provable).
    Why the rest is left out goes to `notes`."""
    new_socs = sorted(set(socs) - set(fm.get("socs") or []))
    if not new_socs:
        return [], [], [], []
    refused = {b for b, _ in refused_pairs}
    cands = {soc: _soc_proof_urls(soc, res, refused, board_soc) for soc in new_socs}
    if not any(cands.values()):
        notes.append(f"socs not widened (+{','.join(new_socs)}): no citable signal")
        return [], [], [], []
    proof = prove(cands)
    notes += proof.notes
    return proof.chips, proof.urls, (sorted(cands) if proof.unreadable else []), list(proof.judged)


def _would_map(out: dict, fid: str, fm: dict, res: dict, *, root: Path, board_soc, fmd: Path,
               sig_path: Path, old, evidence: dict | None = None, catalog: dict | None = None, prove,
               today: str, d: dict) -> dict:
    """Dry-run: what map_one would write — new recipes, the socs widening, signals.json — as
    out["would_write"] (recipe ids) and out["would_write_paths"] ({"path", "field", "value"})."""
    plan = writers.plan_recipes(fid, res, root=root, board_soc=board_soc, evidence=evidence, catalog=catalog)
    out.update(existing=plan["existing"], refused=plan["refused"])
    out["would_write"] = [rid for rid, *_ in plan["new"]]
    writes = [{"path": f"data/recipes/{rid}/recipe.md", "field": "*", "value": rid} for rid in out["would_write"]]
    chips, retry, rechecked = [], [], []
    try:
        chips, _, retry, rechecked = _widening(fm, plan["socs"], plan["refused"], res, board_soc, prove, out["notes"])
    except ValueError as e:
        out["notes"].append(f"socs not widened: {str(e)[:160]}")
    if chips:
        writes.append({"path": str(fmd.relative_to(root)), "field": "socs", "value": chips})
    if _signals_json(d, res, old, fm, today, retry, rechecked)[0] is not None:
        writes.append({"path": str(sig_path.relative_to(root)), "field": "*", "value": None})
    out["would_write_paths"] = writes
    return out


def _pending(old: dict) -> set[str]:
    """The chips a retry mark waits for (a mark naming none waits for nothing)."""
    mark = old.get(WIDENING_RETRY)
    return set(mark.get("chips") or []) if isinstance(mark, dict) else set()


def _signals_json(d: dict, res: dict, old: dict | None, fm: dict, today: str, retry: list,
                  rechecked: list) -> tuple[dict | None, bool]:
    """(the signals.json to write, whether the old one is kept): the fresh read, or the old file when a degraded read
    resolved fewer boards (_keeps_old_signals), carrying the retry mark the selector honours despite FRESH_DAYS for
    the `retry` chips (dated today) and for the chips the old mark still waits on (_waiting, their old date); no mark
    when no chip waits. The document is None when the file on disk would not change."""
    kept = _keeps_old_signals(int(d.get("errors") or 0), old, res["boards"])
    base = old if kept else {**d, "resolved": {"boards": sorted(res["boards"]), "socs": sorted(res["socs"]),
                                               "unresolved": sorted({s["token"] for s in res["unresolved"]})}}
    doc = {k: v for k, v in base.items() if k != WIDENING_RETRY}
    chips = sorted(set(retry) | _waiting(old, int(d.get("errors") or 0), rechecked, fm.get("socs") or []))
    if chips:
        mark = (old or {}).get(WIDENING_RETRY)
        day = mark.get("day") if not retry and isinstance(mark, dict) and mark.get("day") else today
        doc[WIDENING_RETRY] = {"day": day, "chips": chips}
    return (None if doc == old else doc), kept


def _waiting(old: dict | None, errors: int, rechecked: list, listed: list) -> set[str]:
    """The chips the old retry mark waits on that this read gave no verdict and the record does not list yet: kept only
    after a degraded read (an endpoint failed, so the chip's signal may be the one hidden); a complete read that no
    longer names a chip ends its wait."""
    if not old or not errors:
        return set()
    return _pending(old) - set(rechecked) - set(listed)


def _keeps_old_signals(errors: int, old: dict | None, new_boards) -> bool:
    """A degraded read (some endpoints failed) that resolved fewer boards keeps the old signals.json."""
    old_boards = set(((old or {}).get("resolved") or {}).get("boards") or [])
    return bool(errors and old and not set(new_boards) >= old_boards)


def run(ctx, budget: int = DEFAULT_BUDGET, api=None, raw=None, fresh_days: int = FRESH_DAYS,
        only: list[str] | None = None, raw_bytes=None):
    """The Track B stage for jr/tick.py: returns a tick.StageResult. `only` (the CLI's
    --firmware) names the firmware to map, in order, ignoring the selector and its freshness
    skip — the manual lane's way to point at a known under-mapped repo."""
    import tick
    now = ctx.now
    today = now.strftime("%Y-%m-%d")
    api = api or (lambda path: json.loads(ctx.gh("api", path).stdout))    # ctx.gh is budget-wrapped
    raw = ctx.budget.wrap(raw or derive.default_raw, "raw")
    raw_bytes = ctx.budget.wrap(raw_bytes or widening_proof.default_raw_bytes, "raw")   # the widening check's reads
    led = memory.load(ctx.ledger_path)   # read-only: the open-PR skip reads the hydrated ledger (tick.hydrate_open_pr_ledger)
    pending = pending_prs.of(ctx)
    paths, lines, admitted, rejects, needs_human, items, would_write = [], [], 0, {}, False, [], []
    retract_left = review_routing.MAX_SELF_CORRECTIONS

    def base_commit():
        try:
            return (getattr(ctx.git("-C", str(ctx.root), "rev-parse", "HEAD"), "stdout", "") or "").strip()
        except Exception:  # noqa: BLE001 — no base commit means no retraction, never a failed tick
            return None

    def reject(key):
        rejects[key] = rejects.get(key, 0) + 1

    if only:
        candidates = []
        for fid in only:
            fmd = ctx.root / "data" / "firmware" / fid / "firmware.md"
            if not fmd.exists() or not owner_repo_of(tools._frontmatter(fmd).get("url", "")):
                lines.append(f"{fid}: not a catalogued firmware with a GitHub url, skipped")
                continue
            candidates.append(fid)
    else:
        candidates = select_firmware(ctx.root, budget + len(pending), now, fresh_days)
    # A firmware an open (or vetoed) Jr tick PR changes — its record or ANY of its recipes, read from
    # the PR's own file list (jr/pending_prs.py) — is never mapped again, onto the same boards or new
    # ones: origin/main still shows it under-mapped, so the selector re-picks it every hour, and its
    # ledger record cannot say so when it is already catalogued (`merged`; #1500 … #1511). Skipped
    # before the budget: the slot goes to the next firmware.
    chosen = []
    for fid in candidates:
        if not only and len(chosen) >= budget:
            break
        hold = pending.hold(fid)
        if hold:
            reject(hold.reason)
            lines.append(f"{fid}: skip {hold.reason} ({hold.note})")
            continue
        chosen.append(fid)

    for fid in chosen:
        # An id already sitting in an OPEN Jr PR — marked `proposed` in the worktree ledger at tick
        # start (tick.hydrate_open_pr_ledger extracts ids from both data/firmware/<id> and
        # data/recipes/<board>__<id> paths). A tick's boardmap output lives on its un-merged branch,
        # so origin/main still shows the firmware as under-mapped and the selector re-picks it; this
        # gate stops the SAME signals.json + recipes being re-derived into a second PR (#165/#166).
        # Mirrors stage_admit's already_proposed check; fires BEFORE the budget test — no wasted call.
        rec = memory.lookup(led, firmware_id=fid)
        if rec and rec.get("status") == "proposed" and not memory.is_expired(rec, now):
            reject("already_proposed")
            lines.append(f"{fid}: skip already_proposed ({rec.get('pr_ref') or 'an open PR covers this firmware'})")
            continue
        if ctx.budget.remaining_calls() < CALLS_PER_FIRMWARE or ctx.budget.remaining_seconds() < SECONDS_PER_FIRMWARE:
            lines.append(f"stopped before {fid}: tick budget low ({ctx.budget.remaining_calls()} calls, "
                         f"{ctx.budget.remaining_seconds():.0f}s left)")
            break
        try:
            r = map_one(fid, root=ctx.root, api=api, raw=raw, today=today, dry_run=ctx.dry_run,
                        retract_limit=retract_left, head=base_commit, raw_bytes=raw_bytes,
                        check_time=lambda: ctx.budget.charge(0, "widening check"))    # raises once the time is spent
        except BudgetExceeded as e:
            lines.append(f"stopped during {fid}: {e}")          # derive is read-only: nothing half-written
            break
        except Exception as e:  # noqa: BLE001 — one firmware must not kill the stage or the tick
            reject("error")
            needs_human = True
            lines.append(f"{fid}: failed {type(e).__name__}: {str(e)[:120]}")
            continue
        if r.get("failed"):
            reject("unreadable")
            lines.append(f"{fid}: {r['notes'][-1]}")
            continue
        paths += r["paths"]
        admitted += len(r["written"])
        retract_left -= len(r["retracted"])
        if not ctx.dry_run and (r["written"] or r["socs_added"]):
            items.append({"kind": "recipes", "firmware": fid, "written": list(r["written"]), "existing": len(r["existing"]),
                          "socs_added": list(r["socs_added"]), "signals": r["signals"], "unresolved": r["unresolved"],
                          "kinds": dict(r.get("kinds") or {}), "notes": [n for n in r["notes"] if "release" in n or "degraded" in n]})
        refused = [(board, refusal_kind(why)) for board, why in r["refused"]]
        for _, kind in refused:
            reject(kind)
        extra = "".join(f"; {n}" for n in r["notes"] if n.startswith(("socs not widened", "signals marked for retry",
                                                                         "degraded read", "retraction deferred")))
        if refused:
            extra += "; refused " + ", ".join(f"{board} ({kind})" for board, kind in refused)
        if r["retracted"]:
            extra += f"; retracted {', '.join(r['retracted'])}"
        if ctx.dry_run:
            would_write += r.get("would_write_paths", [])
            lines.append(f"{fid}: {r['signals']} signals, would write {len(r.get('would_write', []))} recipe(s), "
                         f"{r['unresolved']} unresolved{extra}")
        else:
            lines.append(f"{fid}: +{len(r['written'])} recipe(s), {len(r['existing'])} existing, "
                         f"{r['signals']} signals, {r['unresolved']} unresolved"
                         + (f", socs +{','.join(r['socs_added'])}" if r["socs_added"] else "") + extra)
    summary = "; ".join(lines) if lines else "no firmware selected"
    return tick.StageResult("boardmap", paths=paths, summary=summary, admitted=admitted, rejects=rejects,
                            needs_human=needs_human, items=items, would_write=would_write)
