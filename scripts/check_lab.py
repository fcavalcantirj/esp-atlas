#!/usr/bin/env python3
"""The trusted re-check of the hardware lab's `tested` facts (scripts/check_lab.py; human-only).

docs/handovers/2026-11-30-jr-hardware-lab, S2. Run from main's (the jr-trusted tag's) code, never the PR's.

verify_tested(head)        for a recipe whose `tested` is new or changed, from the record alone:
                           - the board and its serial are listed in main's jr/lab_boards.json;
                           - the asset, re-fetched, hashes to `tested.sha256` and is a merged image for that board's chip
                             whose partition table fits its flash (jr/esp_image.validate_merged);
                           - the log, re-fetched from its immutable URL, names this recipe, this board and this sha256;
                           - its first capture, re-judged by jr/lab/verdict.py, gives `tested.status` and
                             `tested.resets`; for `broken` the log holds exactly a second capture, which re-judges as
                             the broken signal too. A capture is re-judged verbatim, as the runner judged it: only the
                             lab's own header lines (and a composed item's usb block) are set apart, never a console
                             line that starts with `# `.
                           A composed `tested` (`installed_with`, SPEC-coverage-verification.md amendment 2026-12-14):
                           the board opts in (`compose_apps`) and `installed_with` is its listed parking image; the
                           recipe carries no flash rail; both files re-fetched hash to their records; the composition
                           re-made from them (jr/esp_image.compose) puts the app at `tested.offset` and hashes to the
                           log's `# composed` line; the capture is re-judged with the log's USB lines
                           (verdict.judge_with_usb), which count only at the lab's cadence over `capture_seconds`.
check_recipe(base, head)   the same, plus the lab's scope for a jr/lab-* PR (scripts/data_merge.py): only `tested`,
                           `flash` (adding `bin_url`/`offset` equal to the tested asset), appended sources[] rows for
                           those fields, and `verified_at` may change; the body never.

PASS, FAIL (with the reasons), or INCONCLUSIVE when a fetch fails: a network or lab failure is never a verdict.
Any PR that changes a `tested` fact is checked (`--pr-dir pr --state-root main`), so no PR of any kind can add a badge
the lab did not earn.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for p in (REPO / "jr", REPO / "apps" / "core" / "src", REPO / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import esp_image  # noqa: E402
from esp_atlas_core.frontmatter import parse_frontmatter_text  # noqa: E402
from lab import verdict  # noqa: E402

PASS, FAIL, INCONCLUSIVE = "PASS", "FAIL", "INCONCLUSIVE"
LAB_FIELDS = ("tested", "flash", "sources", "verified_at")
LAB_SOURCE_FIELDS = ("tested.asset_url", "tested.log_url", "tested.installed_with.url", "flash.bin_url")
LOG_HOSTS = ("raw.githubusercontent.com",)
# esp_atlas_core.flash.ALLOWED_BIN_HOSTS, copied: importing flash would pull the catalog (firmware, search, db) into
# every gate's closure. scripts/test_check_lab.py keeps the two equal.
BIN_HOSTS = frozenset({"github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"})
SCHEMA = REPO / "schema" / "recipe.schema.json"
CAPTURE_SEPARATOR = verdict.CAPTURE_SEPARATOR
HEADER_LINES = 5                  # jr/lab/run.py `_write`: the lab's fixed lines before any capture
# each of those lines, as `_write` prints it: only lines that are all of these are dropped before the re-judgment
HEADER = tuple(re.compile(rx) for rx in (r"# esp-atlas lab capture", r"# recipe \S+ board \S+ serial \S+",
                                         r"# asset \S+", r"# sha256 [0-9a-f]{64}",
                                         r"# run \S+ status \S+ resets \d+ capture \d+s"))
STATUS_OF = {verdict.BOOTS: "boots", verdict.BROKEN_SIGNAL: "broken"}
COMPOSED_LINE = "# composed parking {url} sha256 {sha} slot {slot:#x} size {size:#x} composed_sha256 {composed}"


class FetchFailed(Exception):
    """The asset or the log could not be read: INCONCLUSIVE, never FAIL."""


def allowed(url: str) -> bool:
    from urllib.parse import urlparse
    u = urlparse(url or "")
    return u.scheme == "https" and (u.hostname in BIN_HOSTS or u.hostname in LOG_HOSTS)


def default_fetch(url: str) -> bytes:
    import safe_fetch
    if not allowed(url):
        raise FetchFailed(f"{url} is not on an allowed host")
    got = safe_fetch.fetch_capped(url)
    if got.data is None:
        raise FetchFailed(f"{url}: {got.reason} {got.detail}"[:200])
    off = [h for h in got.hops if not allowed(h)]
    if off:
        raise FetchFailed(f"a redirect left the allowed hosts: {off[0]}")
    return got.data


def _shape(head: dict) -> list[str]:
    """`tested` against this checkout's schema (the tag's, never the PR's), and its two sources[] rows."""
    import jsonschema
    t = head.get("tested")
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]["tested"]
    try:
        jsonschema.validate(t, schema)
    except jsonschema.ValidationError as e:
        return [f"schema: tested: {e.message}"[:200]]
    cited = {}
    for s in head.get("sources") or []:
        if isinstance(s, dict):
            cited.setdefault(s.get("field"), set()).add(s.get("url"))
    missing = [f"tested.{k}: no sources[] row citing that url" for k in ("asset_url", "log_url")
               if t.get(k) not in cited.get(f"tested.{k}", set())]
    if "installed_with" in t and t["installed_with"]["url"] not in cited.get("tested.installed_with.url", set()):
        missing.append("tested.installed_with.url: no sources[] row citing that url")
    return missing


def _parse(text: str) -> tuple[dict | None, str]:
    try:
        fm, body = parse_frontmatter_text(text or "")
    except Exception:  # noqa: BLE001 — unreadable frontmatter is a FAIL with that reason
        return None, ""
    return (fm if isinstance(fm, dict) else None), body or ""


def _scope(base: dict, head: dict, base_body: str, head_body: str) -> list[str]:
    problems = []
    if base_body.strip() != head_body.strip():
        problems.append("body: the recipe's text changed (the lab changes frontmatter fields only)")
    for k in sorted(set(base) | set(head)):
        if k not in LAB_FIELDS and base.get(k) != head.get(k):
            problems.append(f"{k}: changed ({base.get(k)!r} -> {head.get(k)!r}); the lab may change only {LAB_FIELDS}")
    bf, hf = base.get("flash") or {}, head.get("flash") or {}
    if not isinstance(bf, dict) or not isinstance(hf, dict):
        problems.append("flash: not a mapping")
    else:
        changed = [k for k in bf if bf.get(k) != hf.get(k)]
        added = [k for k in hf if k not in bf]
        if changed or any(k not in ("bin_url", "offset", "method") for k in added) \
                or ("method" in added and hf.get("method") != "release-bin"):
            problems.append(f"flash: the lab only adds bin_url/offset (a release-bin rail); changed {changed}, added {added}")
    bs, hs = base.get("sources") or [], head.get("sources") or []
    if hs[:len(bs)] != bs:
        problems.append("sources: existing rows changed or removed (the lab only appends)")
    else:
        bad = [s.get("field") for s in hs[len(bs):] if not isinstance(s, dict) or s.get("field") not in LAB_SOURCE_FIELDS]
        if bad:
            problems.append(f"sources: appended rows for {bad}; the lab cites only {LAB_SOURCE_FIELDS}")
    return problems


def verify_tested(head: dict, *, boards: dict, fetch) -> dict:
    rid = head.get("id")
    t = head.get("tested")
    if not isinstance(t, dict):
        return {"id": rid, "result": FAIL, "problems": ["no tested fact"]}
    problems = _shape(head)
    if problems:
        return {"id": rid, "result": FAIL, "problems": problems}
    entry = next((b for b in boards.get("boards") or [] if b.get("serial") == t["board_serial"]
                  and b.get("board") == head.get("board")), None)
    if entry is None:
        return {"id": rid, "result": FAIL,
                "problems": [f"board {head.get('board')} with serial {t['board_serial']} is not listed in jr/lab_boards.json"]}
    flash = head.get("flash") or {}
    iw = t.get("installed_with")
    if iw is not None:
        if flash.get("bin_url") or flash.get("parts"):
            # the site's installer writes one image at one offset: it cannot install the composition, and the app alone
            # at the slot is not what the lab tested (amendment 2026-12-14)
            return {"id": rid, "result": FAIL, "problems": ["flash: a composed result never carries a flash path"]}
        if entry.get("compose_apps") is not True:
            return {"id": rid, "result": FAIL,
                    "problems": [f"board {entry['board']} does not opt in to app images (compose_apps)"]}
        park = entry.get("parking") or {}
        if (iw.get("url"), iw.get("sha256")) != (park.get("url"), park.get("sha256")):
            return {"id": rid, "result": FAIL,
                    "problems": ["installed_with: not the parking image jr/lab_boards.json lists for this board"]}
    if t["status"] == "broken" and flash.get("bin_url"):
        # the site blocks installs on the recipe's `status` only (2026-12-10): a rail beside a broken result is an
        # install button for an image the lab watched boot-loop, whoever put the rail there
        return {"id": rid, "result": FAIL, "problems": ["flash: a broken result never carries a flash path (bin_url present)"]}
    if flash.get("bin_url") and (flash["bin_url"] != t["asset_url"] or flash.get("offset", "0x0") != t["offset"]):
        return {"id": rid, "result": FAIL, "problems": ["flash: the rail is not the tested asset at the tested offset"]}
    try:
        data = fetch(t["asset_url"])
    except FetchFailed as e:
        return {"id": rid, "result": INCONCLUSIVE, "problems": [f"asset fetch failed: {e}"]}
    if hashlib.sha256(data).hexdigest() != t["sha256"]:
        return {"id": rid, "result": FAIL, "problems": ["asset: its sha256 is not tested.sha256"]}
    composed_line = None
    if iw is not None:
        try:
            park_data = fetch(iw["url"])
        except FetchFailed as e:
            return {"id": rid, "result": INCONCLUSIVE, "problems": [f"parking image fetch failed: {e}"]}
        if hashlib.sha256(park_data).hexdigest() != iw["sha256"]:
            return {"id": rid, "result": FAIL,
                    "problems": ["installed_with: the parking image's sha256 is not its record"]}
    try:
        chip, size = entry["soc"].replace("-", ""), entry["flash_mb"] * 1024 * 1024
        if iw is not None:
            c = esp_image.compose(park_data, data, chip=chip, flash_bytes=size)
            if c["status"] == esp_image.MERGED_TARGET and f"{c['slot']:#x}" != t["offset"]:
                return {"id": rid, "result": FAIL, "problems": [
                    f"offset: the parking image's slot is {c['slot']:#x}, tested.offset is {t['offset']}"]}
            v = c
            if c["status"] == esp_image.MERGED_TARGET:
                composed_line = COMPOSED_LINE.format(url=iw["url"], sha=iw["sha256"], slot=c["slot"], size=c["size"],
                                                     composed=c["sha256"])
        else:
            v = esp_image.validate_merged(data, chip=chip, flash_bytes=size)
    except ImportError as e:
        # the pinned parser is not installed where this runs: a setup failure, never a verdict (#2298 review). Escaping,
        # it made data_merge skip the PR as "state unreadable" on every run, so it never merged and never timed out
        return {"id": rid, "result": INCONCLUSIVE,
                "problems": [f"image parser unavailable (install jr/requirements-image.txt): {e}"[:240]]}
    if v["status"] != esp_image.MERGED_TARGET:
        return {"id": rid, "result": FAIL,
                "problems": [("composed image: " if iw is not None else "asset: ") + "; ".join(v["reasons"])[:240]]}
    try:
        log = fetch(t["log_url"]).decode("utf-8", "replace")
    except FetchFailed as e:
        return {"id": rid, "result": INCONCLUSIVE, "problems": [f"log fetch failed: {e}"]}
    header = [ln for ln in log.splitlines()[:8] if ln.startswith("# ")]
    if not any(ln.startswith(f"# recipe {rid} board {head.get('board')} ") for ln in header) \
            or f"# sha256 {t['sha256']}" not in header:
        return {"id": rid, "result": FAIL, "problems": ["log: it does not name this recipe, board and sha256"]}
    sections = [s.split("\n") for s in log.split(CAPTURE_SEPARATOR)]
    if len(sections[0]) < HEADER_LINES or not all(rx.fullmatch(ln) for rx, ln in zip(HEADER, sections[0])):
        return {"id": rid, "result": FAIL, "problems": [f"log: its first {HEADER_LINES} lines are not the lab's header"]}
    first = sections[0][HEADER_LINES:]
    if composed_line is not None:
        if first[:1] != [composed_line]:
            return {"id": rid, "result": FAIL,
                    "problems": ["log: its `# composed` line is not the composition re-made here from both files"]}
        first = first[1:]

    def rejudge(lines: list) -> dict:
        if iw is None:
            return verdict.judge("\n".join(lines))
        usb, rest = verdict.split_usb(lines)
        return verdict.judge_with_usb("\n".join(rest), usb, window=t["capture_seconds"])
    judged = rejudge(first)
    if STATUS_OF.get(judged["verdict"]) != t["status"]:
        return {"id": rid, "result": FAIL,
                "problems": [f"log: its capture is judged {judged['verdict']} ({'; '.join(judged['reasons'])[:120]}), "
                             f"not {t['status']}"]}
    if judged["resets"] != t["resets"]:
        return {"id": rid, "result": FAIL,
                "problems": [f"log: its capture re-judges to {judged['resets']} resets, tested.resets is {t['resets']}"]}
    if t["status"] == "broken":
        # `broken` needs a second flash that reproduces the failure: the runner writes exactly two captures for it
        again = rejudge(sections[1]) if len(sections) == 2 else None
        if again is None or again["verdict"] != verdict.BROKEN_SIGNAL:
            seen = f"judged {again['verdict']}" if again else f"absent ({len(sections)} capture section(s))"
            return {"id": rid, "result": FAIL,
                    "problems": [f"log: its second capture is {seen}, so it does not reproduce the broken result"]}
    return {"id": rid, "result": PASS, "problems": []}


def check_recipe(base_text: str, head_text: str, *, boards: dict, fetch) -> dict:
    base, base_body = _parse(base_text)
    head, head_body = _parse(head_text)
    if base is None or head is None:
        return {"id": None, "result": FAIL, "problems": ["unreadable frontmatter at the base or the head"]}
    problems = _scope(base, head, base_body, head_body)
    if problems:
        return {"id": head.get("id"), "result": FAIL, "problems": problems}
    return verify_tested(head, boards=boards, fetch=fetch)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pr-dir", type=Path, required=True, help="the PR's checkout (data only)")
    ap.add_argument("--state-root", type=Path, required=True, help="main's checkout: its recipes and lab_boards.json")
    a = ap.parse_args(argv)
    boards = json.loads((a.state_root / "jr" / "lab_boards.json").read_text(encoding="utf-8"))
    rc, n = 0, 0
    for path in sorted((a.pr_dir / "data" / "recipes").glob("*/recipe.md")):
        rel = path.relative_to(a.pr_dir)
        head, _ = _parse(path.read_text(encoding="utf-8"))
        base_path = a.state_root / rel
        base = _parse(base_path.read_text(encoding="utf-8"))[0] if base_path.exists() else {}
        if not head or (head.get("tested") == (base or {}).get("tested")):
            continue
        n += 1
        r = verify_tested(head, boards=boards, fetch=default_fetch) if head.get("tested") else \
            {"id": head.get("id"), "result": PASS, "problems": []}
        print(f"check_lab: {r['id']}: {r['result']} {'; '.join(r['problems'])}".rstrip())
        if r["result"] == FAIL:
            rc = 1
        elif r["result"] == INCONCLUSIVE:
            print(f"::warning::check_lab {r['id']}: INCONCLUSIVE ({'; '.join(r['problems'])[:160]}); data_merge re-checks before any merge")
    print(f"check_lab: {n} changed tested fact(s)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
