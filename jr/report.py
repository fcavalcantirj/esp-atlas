"""EspAtlas Jr — the tick's report (jr/report.py): one deterministic line, one PR body.

PLAN §3.2 step 11: every tick ends with ONE Telegram line, always — gauge, allocation, what was
admitted, rejects by reason, the PR link, the budget. And every tick PR carries a body that a
human can review without opening a diff. Both are rendered from the tick's own numbers, never
from a model: the Groq headline that jr/pr_summary.py could add is deliberately NOT used here
(deterministic where it matters; an LLM in the report path would make the tick's output
non-reproducible). pr_summary's deterministic pieces stay available for Phase 3 stages that
author firmware facts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pending_prs
import review_memory


@dataclass
class TickReport:
    """Everything the tick learned, in the order the report reads it out."""
    when: datetime
    dry_run: bool = False
    base_sha: str = ""
    boards_pct: float | None = None
    overall_pct: float | None = None
    allocation: str = ""
    split: dict | None = None                          # the hourly {"backfill", "firmware"} units this tick ran
    yields: dict | None = None                         # jr/yield_ledger.lane_yield over the trailing window
    stall: dict | None = None                          # {"lanes", "stall_ticks", "yields"} per lane when a lane produced nothing over its stall window
    stages: list = field(default_factory=list)        # [{"name", "paths", "summary", "needs_human", "items", "review"}]
    extra_paths: list = field(default_factory=list)    # tick-owned paths outside stages (data-trend snapshot)
    data_row: dict | None = None                       # SPEC-data-trend.md row for this tick
    data_delta: dict | None = None                     # its diff vs the prior day (None on first snapshot)
    demand_signal: dict | None = None                  # SPEC-demand-steering.md steer_signal (fresh snapshot only)
    alignment: dict | None = None                      # SPEC-demand-steering.md alignment (fresh snapshot only)
    demand_meta: dict | None = None                    # {"stale","age_days","date"} when a snapshot loaded, else None
    admitted: int = 0
    rejects: dict = field(default_factory=dict)       # reason -> count
    memory: dict = field(default_factory=dict)        # {"expired", "merged", "rejected", "removed"}
    hydrated: list = field(default_factory=list)       # firmware ids marked proposed from open Jr PRs at tick start
    review_decisions: list = field(default_factory=list)  # ids whose owner-review decision was read from jr-review PRs
    carried: list = field(default_factory=list)         # [{"pr", "id"}]: TTL'd decisions carried from open tick PRs
    review_prs: list = field(default_factory=list)     # open jr-review PRs: {"number", "headRefName", "age_hours", "conflicting"}
    review_cap: int = 0                                # the cap the tick checked (0 = not checked)
    review_capped: str = ""                            # non-empty → the jr-review cap skipped stages, why
    revalidate: dict | None = None
    guard: dict | None = None                         # {"ok": bool, "output": str}
    publish: dict | None = None                       # PublishResult.as_dict()
    budget: str = ""
    warnings: list = field(default_factory=list)      # dry-run preflight notes, never fatal
    ci_watch: dict = field(default_factory=dict)      # jr/ci_watch.watch() result (SPEC-jr-self-heal.md)
    stall_watch: dict = field(default_factory=dict)   # jr/ci_watch.stall_watch() result (§1b: a silent lane is an incident)
    abort_watch: dict = field(default_factory=dict)   # jr/ci_watch.abort_watch() result (§1c: a repeated abort is an incident)

    chores: dict = field(default_factory=dict)        # jr/chores.run() result (§1d: conflicts and agent BLOCKs become PR fixes)
    work_audit: dict = field(default_factory=dict)    # {class: {state: n}} from docs/demand/work-receipts.json (the audit block)
    admit_progress: dict = field(default_factory=dict)
    refreshed: list = field(default_factory=list)      # jr/review_refresh.refresh() results for own review PRs  # jr/admit_progress.watch() result: the admit stall alarm
    dry_writes: list = field(default_factory=list)    # dry-run: tick-owned would-be writes (ledger, trend), {"path","field","value"}
    aborted: str = ""                                 # non-empty → the tick stopped early, why
    degraded: str = ""                                # non-empty → firmware stages skipped (pending-PR inventory incomplete), why

    @property
    def paths(self) -> list[str]:
        out: list[str] = []
        for s in self.stages:
            for p in s.get("paths", []):
                if p not in out:
                    out.append(p)
        for p in self.extra_paths:
            if p not in out:
                out.append(p)
        return out

    @property
    def would_write(self) -> list[dict]:
        """Dry-run: every write a real run would make — each stage's, then the tick's own."""
        return [w for s in self.stages for w in s.get("would_write", [])] + list(self.dry_writes)

    @property
    def needs_human(self) -> bool:
        return any(s.get("needs_human") for s in self.stages)

    @property
    def review(self) -> list[dict]:
        """Every stage's needs-owner-review repos (the device-build gate's needs_review verdicts)."""
        return [it for s in self.stages for it in (s.get("review") or [])]


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.1f}%"


def render_review_prs(r: TickReport) -> str:
    """` · jr-review open N: #12 30h, #15 4h (conflicting)` — the PRs waiting for the owner."""
    if not r.review_prs:
        return ""
    def one(pr: dict) -> str:
        age = pr.get("age_hours")
        return (f"#{pr.get('number')} {'?' if age is None else int(age)}h"
                + (" (conflicting)" if pr.get("conflicting") else ""))
    return f" · jr-review open {len(r.review_prs)}: " + ", ".join(one(pr) for pr in r.review_prs)


def render_line(r: TickReport) -> str:
    """The one line. Telegram-friendly, no markdown tables, every field always present."""
    stamp = r.when.strftime("%Y-%m-%d %H:%M UTC")
    head = "jr-tick" + (" (dry-run)" if r.dry_run else "")
    if r.aborted:
        return f"🛑 {head} {stamp}: aborted — {r.aborted}{render_review_prs(r)} · {r.budget}".rstrip(" ·")
    deg = f"⚠️ degraded — {r.degraded} · " if r.degraded else ""
    mem = r.memory or {}
    mem_txt = (f"memory expired {mem.get('expired', 0)} / merged {mem.get('merged', 0)} / "
               f"rejected {mem.get('rejected', 0)} / removed {mem.get('removed', 0)}"
               + (f" / carried {len(r.carried)}" if r.carried else ""))
    rej = ", ".join(f"{k} {v}" for k, v in sorted(r.rejects.items())) or "none"
    if r.publish and r.publish.get("published"):
        pr = r.publish.get("pr_url") or "(no url)"
        pr_txt = f"PR {pr}" + (" · auto-merge" if r.publish.get("auto_merge") else f" · {r.publish.get('reason') or 'human merge'}")
    elif r.publish:
        pr_txt = f"no PR ({r.publish.get('reason') or 'nothing to publish'})"
    elif r.paths or (r.dry_run and r.would_write):
        pr_txt = "no PR (dry-run)" if r.dry_run else "no PR"
    else:
        pr_txt = "nothing to do"
    guard_txt = "" if r.guard is None else (" · guard green" if r.guard.get("ok") else " · guard RED")
    reval = ""
    if r.revalidate:
        reval = " · revalidate " + ("ok" if r.revalidate.get("ok") else str(r.revalidate.get("status") or r.revalidate.get("skipped") or "failed"))
    warn = "".join(f" · ⚠ {w}" for w in r.warnings)
    done = [f"#{x.get('pr')}" for x in r.refreshed if x.get("status") in ("refreshed", "would_refresh")]
    if done:
        warn = f" · refreshed {', '.join(done)}" + warn
    stage_txt = "".join(f" · {s.get('name', 'stage')}: {s.get('summary', '')[:300]}" for s in r.stages if s.get("summary"))
    if r.dry_run and r.would_write:
        stage_txt += render_would_write(r.would_write)
    return (f"🤖 {head} {stamp}: {deg}boards {_pct(r.boards_pct)} (overall {_pct(r.overall_pct)}) · "
            f"{r.allocation or 'allocation n/a'} · admitted {r.admitted} · rejects {rej} · "
            f"{mem_txt}{guard_txt}{reval} · {pr_txt}{render_review_prs(r)}{stage_txt}{warn} · {r.budget}").rstrip(" ·")


def render_would_write(writes: list[dict]) -> str:
    """Dry-run: every would-be write, grouped by file — ` · would write N in M file(s): p[f1,f2], …`."""
    by_path: dict = {}
    for w in writes:
        by_path.setdefault(w.get("path"), []).append(str(w.get("field")))
    files = ", ".join(f"{p}[{','.join(dict.fromkeys(fields))}]" for p, fields in by_path.items())
    return f" · would write {len(writes)} in {len(by_path)} file(s): {files}"


def _paren(value: str, delta, fmt) -> str:
    """`<value> (<±delta>)` when a baseline exists, else just `<value>`."""
    return value if delta is None else f"{value} ({fmt(delta)})"


def render_data_line(row: dict | None, delta: dict | None, demand: dict | None = None) -> str:
    """The ONE data-quality trend line for the PR body (SPEC-data-trend.md): finite %, the two
    lead board fields, firmware volume and compat density — each with its day-over-day delta when a
    baseline exists. Deterministic; read straight off the stored row+delta.

    `demand` (SPEC-demand-steering.md, fresh snapshot only) extends the line with the supply×demand
    alignment: `· demand: aligned XX% · N uncovered`."""
    if not row:
        return ""
    bf = row.get("board_fields", {})
    df = (delta or {}).get("board_fields", {})
    usb = bf.get("usb_serial", {}).get("count", 0)
    gs = bf.get("getting_started", {}).get("count", 0)
    sgn = lambda n: (f"+{n}" if n >= 0 else str(n))          # noqa: E731
    sgnf = lambda v, nd: (f"+{v:.{nd}f}" if v >= 0 else f"{v:.{nd}f}")  # noqa: E731
    parts = [
        "📊 data:",
        _paren(f"finite {row.get('finite_overall_pct', 0.0):g}%", (delta or {}).get("finite_overall_pct") if delta else None, lambda v: sgnf(v, 1)),
        "· " + _paren(f"usb_serial {usb}", df.get("usb_serial") if delta else None, sgn),
        "· " + _paren(f"gs {gs}", df.get("getting_started") if delta else None, sgn),
        "· " + _paren(f"firmware {row.get('firmware_count', 0)}", (delta or {}).get("firmware_count") if delta else None, sgn),
        "· " + _paren(f"compat {row.get('compat_density', 0.0):g}/bd", (delta or {}).get("compat_density") if delta else None, lambda v: sgnf(v, 2)),
    ]
    if demand:
        parts.append(f"· demand: aligned {demand.get('aligned_pct', 0)}% · {demand.get('uncovered', 0)} uncovered")
    return " ".join(parts)


def render_demand_section(r: "TickReport") -> list[str]:
    """The '### Demand alignment' section for the PR body (SPEC-demand-steering.md).

    A fresh snapshot renders the full section: the aligned-% headline, the UNCOVERED worklist
    (Jr's authoring path), and a SEPARATE RANKS_POORLY list clearly labelled as an SEO/human
    report that is NOT Jr's authoring path. A stale or missing snapshot renders ONE honest line
    instead — never a section, because the steer stood down."""
    meta = r.demand_meta
    align = r.alignment
    if align and meta and not meta.get("stale"):
        counts = align.get("counts", {})
        lines = ["### Demand alignment", ""]
        lines.append(
            f"Supply×demand: **aligned {align.get('aligned_pct', 0)}%** of demand weight · "
            f"{counts.get('UNCOVERED', 0)} uncovered · {counts.get('RANKS_POORLY', 0)} ranks-poorly (SEO) · "
            f"{counts.get('COVERED_OK', 0)} covered · snapshot {meta.get('date')} (age {meta.get('age_days')}d, "
            f"bias {(r.demand_signal or {}).get('bias', 0.0):+g})")
        lines.append("")
        worklist = [it for it in align.get("demanded_but_missing", []) if it.get("gap") == "UNCOVERED"]
        lines.append("**Demanded but missing — Jr worklist (UNCOVERED, the authoring path):**")
        if worklist:
            for it in worklist:
                res = it.get("resolved") or {}
                target = res.get("firmware_token") or res.get("part") or res.get("board") or res.get("chip") or "?"
                track = "B/firmware" if res.get("firmware_token") else "A/backfill"
                lines.append(f"- `{it.get('term')}` — w={it.get('weight')} · imp {it.get('impressions') or '?'} "
                             f"· → `{target}` (Track {track})")
        else:
            lines.append("- none")
        lines.append("")
        seo = (r.demand_signal or {}).get("ranks_poorly") \
            or [it for it in align.get("demanded_but_missing", []) if it.get("gap") == "RANKS_POORLY"]
        lines.append("**RANKS_POORLY (SEO — human, NOT Jr's authoring path):**")
        if seo:
            for it in seo[:5]:
                lines.append(f"- `{it.get('term')}` — imp {it.get('impressions') or '?'}, "
                             f"ctr {it.get('ctr')}, pos {it.get('position')}")
        else:
            lines.append("- none")
        lines.append("")
        return lines
    if meta and meta.get("stale"):
        return [f"_demand snapshot stale (age {meta.get('age_days')}d) — not steering_", ""]
    return ["_demand snapshot missing — not steering_", ""]


def _fmt_repo_check(it: dict) -> str:
    """The repository line: a fork/archived claim only when the item carries that field."""
    stars, forks = it.get("stars"), it.get("forks")
    pop = f"{stars if stars is not None else '?'} ★ / {forks if forks is not None else '?'} forks"
    claims = ["public GitHub repository"]
    if it.get("fork") is not None:
        claims.append("a fork" if it["fork"] else "not a fork")
    if it.get("archived") is not None:
        claims.append("ARCHIVED" if it["archived"] else "not archived")
    return (f"  - ✅ {', '.join(claims)} · {pop} (floor: 25 stars or 25 forks)"
            + (f" · license {it['license']}" if it.get("license") else ""))


def _fmt_board_check(it: dict) -> list[str]:
    """The board line: absent chip/evidence are omitted, an absent board reads `unknown`, and the
    `→ recipe` part (and the ✅) appear only when a recipe was written. No board and no recipe: none."""
    if not it.get("board") and not it.get("recipe"):
        return []
    line = f"board `{it.get('board') or 'unknown'}`"
    if it.get("chip"):
        line += f" ({it['chip']})"
    if it.get("evidence"):
        line += f": {it['evidence']}"
    if not it.get("recipe"):
        return [f"  - {line}"]
    return [f"  - ✅ {line} → recipe `{it['recipe']}`, status unverified"]


def _fmt_firmware_item(it: dict) -> list[str]:
    head = f"- **{it.get('name') or it.get('id') or 'unknown'}** (`{it.get('id') or 'unknown'}`)"
    out = [head + (f" — {it['url']}" if it.get("url") else ""),
           _fmt_repo_check(it),
           "  - ✅ not already catalogued (repository, name tokens, repository id)",
           *_fmt_board_check(it),
           "  - ✅ schema-valid, cite-or-omit (guard green)"]
    if it.get("submission"):
        out.append(f"  - via submission #{it['submission']} (answered there)")
    if it.get("needs_human"):
        out.append("  - ⚠️ flagged needs-human: a person reviews before merge")
    return out


def _fmt_recipes_item(it: dict) -> list[str]:
    kinds = ", ".join(f"{k} {v}" for k, v in sorted((it.get("kinds") or {}).items(), key=lambda kv: (-kv[1], kv[0])))
    head = f"- **{it.get('firmware')}** — +{len(it.get('written') or [])} recipe(s)"
    if it.get("existing"):
        head += f", {it['existing']} existing kept"
    out = [head]
    for rid in it.get("written") or []:
        out.append(f"  - ✅ `{rid}` — board named in the repo's own build files, cited; status unverified")
    if it.get("socs_added"):
        out.append(f"  - ✅ socs widened: +{', '.join(it['socs_added'])} (cited)")
    out.append(f"  - evidence: {it.get('signals', 0)} signal(s){' — ' + kinds if kinds else ''}; {it.get('unresolved', 0)} token(s) name no catalogued board")
    for n in it.get("notes") or []:
        out.append(f"  - note: {n}")
    return out


def render_review_section(r: TickReport) -> list[str]:
    """Repos the device-build evidence gate would not guess about (jr/device_evidence.py
    needs_review): one line each, the citing URL and why it is ambiguous. Empty when none. Since
    2026-12-11 nobody is asked: the rejection is recorded and the PR routes on its files alone."""
    if not r.review:
        return []
    lines = ["### Not admitted — no ESP target stated"]
    for it in r.review:
        lines.append(f"- `{it.get('repo')}` (`{it.get('id')}`) — {it.get('kind')} {it.get('url')}: {it.get('why')}")
    lines.append("Recorded, and no person is asked: cite-or-omit omits a repo whose build evidence names no ESP "
                 "target. Jr re-checks it when that evidence changes or the decision expires.")
    lines.append(review_memory.render_marker(r.review))
    lines.append("")
    return lines


def render_audit_section(r: TickReport) -> list[str]:
    """SPEC-espatlas-jr.md §3d rule 5: the after-the-fact audit of Jr's autonomy, in every tick PR: the
    units each lane got and what it produced over the window, the stall incidents this tick recorded or
    resolved, and the demand work by class and state (from main's receipts). Empty when the tick carried
    none of it (a manual --track run)."""
    out: list[str] = []
    if r.split:
        out.append("### Autonomy audit")
        out.append(f"- split: backfill {r.split.get('backfill')} / firmware {r.split.get('firmware')} unit(s)"
                   + (f" · {_yield_text(r.yields)}" if r.yields and r.yields.get('ticks_in_window') else " · yield: no window yet"))
        if r.stall_watch:
            rec = r.stall_watch.get("incidents") or []
            res = r.stall_watch.get("resolved") or []
            would = r.stall_watch.get("would") or []
            out.append(f"- stall incidents: recorded {len([i for i in rec if 'already open' not in str(i)])}, "
                       f"already open {len([i for i in rec if 'already open' in str(i)])}, resolved {len(res)}"
                       + (f", dry run would {len(would)}" if would else "")
                       + ("" if r.stall_watch.get("status") == "ok" else f" · watch {r.stall_watch.get('status')}"))
        if r.work_audit:
            parts = [f"{cls}: " + ", ".join(f"{state} {n}" for state, n in sorted(states.items()))
                     for cls, states in sorted(r.work_audit.items())]
            out.append("- demand work (receipts on main): " + " · ".join(parts))
        if r.review_cap:
            import review_routing
            out.append("- " + review_routing.queue_line(r.review_prs, r.review_cap))
        out.append("")
    return out


def _yield_text(y: dict) -> str:
    lanes = ("backfill", "firmware", "topics")
    return "yield " + " ".join(f"{l} {(y.get(l) or {}).get('produced', 0)}/{(y.get(l) or {}).get('units', 0)}u" for l in lanes) \
        + f" over {y.get('ticks_in_window')} tick(s)"


def render_pr_body(r: TickReport) -> str:
    """The PR as a VERDICT a human can read top to bottom: what is proposed and which gates it
    passed (one checklist per record), what was skipped (counts only — the launcher backlog is
    hundreds of entries, remembered with TTLs, never listed), one summary line, and the raw
    stage log folded away for debugging. Deterministic; no model wrote any of it."""
    lines = [f"EspAtlas Jr tick — {r.when.strftime('%Y-%m-%d %H:%M UTC')}", ""]
    lines.append(f"Base `{r.base_sha or 'origin/main'}` · boards {_pct(r.boards_pct)} · overall {_pct(r.overall_pct)}"
                 + (f" · {r.allocation}" if r.allocation else ""))
    fresh_demand = r.alignment if (r.demand_meta and not r.demand_meta.get("stale")) else None
    data_line = render_data_line(r.data_row, r.data_delta, demand=fresh_demand)
    if data_line:
        lines.append(data_line)
    lines.append("")
    items = [(s.get("name"), it) for s in r.stages for it in (s.get("items") or [])]
    lines.append("### Proposed in this PR")
    if not items:
        lines.append("Nothing new — memory reconciliation only (the ledger records merges, vetoes and expiries).")
    n_records = n_recipes = 0
    for _stage, it in items:
        if it.get("kind") == "firmware":
            n_records += 1
            n_recipes += 1
            lines += _fmt_firmware_item(it)
        elif it.get("kind") == "recipes":
            n_recipes += len(it.get("written") or [])
            lines += _fmt_recipes_item(it)
    identity = pending_prs.render_identity([it for _stage, it in items])
    if identity:
        lines.append(identity)          # the repository ids the next ticks hold this PR's firmware by
    if r.carried:
        refs = ", ".join(dict.fromkeys(c.get("pr") for c in r.carried))
        lines.append(f"Carried {len(r.carried)} decision(s) from open tick PR(s) {refs} (held for review or "
                     "superseded), so they reach main with this PR.")
    lines.append("")
    lines += render_demand_section(r)
    lines.append("### Skipped this tick (not in this PR; remembered with a TTL)")
    if r.rejects:
        for k, v in sorted(r.rejects.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"- {k}: {v}")
    else:
        lines.append("- none")
    lines.append("")
    lines += render_review_section(r)
    mem = r.memory or {}
    guard = "n/a" if r.guard is None else ("green" if r.guard.get("ok") else "RED")
    lines.append("### Summary")
    lines.append(f"{n_records} record(s) · {n_recipes} recipe(s) · guard {guard} · memory expired {mem.get('expired', 0)} / "
                 f"merged {mem.get('merged', 0)} / rejected {mem.get('rejected', 0)} / removed {mem.get('removed', 0)} · {r.budget}")
    lines.append("")
    lines.append("**Merge = accept. Close = veto** (Jr records the veto and does not propose it again for "
                 f"{pending_prs.VETO_TTL_DAYS} days). "
                 "A tick adds records; the only removal is Jr retracting its own unverified recipe, "
                 "with the original kept in `jr/overrides/`.")
    lines.append("")
    lines += render_audit_section(r)
    lines.append("<details><summary>Stage log</summary>")
    lines.append("")
    for s in r.stages:
        summary = s.get("summary", "")
        if len(summary) > 1500:
            summary = summary[:1500].rstrip() + " … (truncated; the tick's stderr log has the rest)"
        flag = " ⚠️ needs a human" if s.get("needs_human") else ""
        lines.append(f"- **{s.get('name', 'stage')}** — {summary}{flag}")
        for p in s.get("paths", []):
            lines.append(f"  - `{p}`")
    lines.append("")
    lines.append("</details>")
    lines.append("")
    lines.append("— 🤖 EspAtlas Jr · hourly tick")
    return "\n".join(line if line == identity else pending_prs.defang(line) for line in lines)   # one marker opening
