#!/usr/bin/env python3
"""Re-prove every build-target claim a change adds (scripts/check_claims.py; Jr redesign plan, step 5).

A build-target recipe says: "At commit S, PlatformIO V resolves env E of repo R to the board option B". This
checker trusts nothing in the record. For each added or changed build-target recipe it:

  1. re-reads repo R's numeric id from the API, and the numeric id of the repo the recipe's FIRMWARE record
     points at; both must equal the claim's (a claim about repo A never sits on firmware B);
  2. re-derives the whole claim from R, S and E alone (jr/claims_pio_sources.claim_for: the tree at S, the
     config files and their blob shas, PlatformIO's own hermetic resolution, every refusal rule, the platform
     package verified against the vendor's digest, the manifest from inside it), and requires it to equal the
     recorded claim field by field, PlatformIO version included;
  3. requires the recipe's board to be the one catalog board whose cited platformio_definitions list exactly
     (board_id, manifest_digest), and the recipe to be status build-target with no flash.

Backfill kind (root-cause plan step 2, 2026-11-26): every board.md the change modifies is judged as a backfill.
Only fields under the gate (BACKFILL_FIELDS) may be ADDED, each with its own new sources[] entry; every other
change (an existing value, the body, an ungated field, an altered citation) fails. The PRE-change board is
handed to Jr's own resolver (jr/board_backfill.backfill_board, write=False) from this trusted checkout, and
every added value and its cited URL must equal what the resolver derives now from the live page; the page's
sha256 is printed. An unreadable page is INCONCLUSIVE. `platformio_definitions` (2026-12-16) is the one gated field
no page grounds: this checkout's linker (jr/platformio_link.derive) re-derives it on MAIN's catalog (--state-root), so
the PR never supplies its own evidence, from the pinned registry tarballs (their sha256 printed), and its citations
must be exactly the manifests the linker cites; unreadable tarballs are INCONCLUSIVE.

Verdicts: PASS (all hold) · FAIL (any differs) · INCONCLUSIVE (a source could not be read; never a pass).
Exit 0 only when every checked recipe PASSes; 1 on any FAIL; 3 on INCONCLUSIVE without FAIL.

Producer/checker skew (Jr autonomy slice 4, 2026-11-30): CI runs this checker from the `jr-trusted` tag while the
tick produced the values with main's resolvers. `--state-root <main checkout>` compares the checker's import
closure (scripts/trusted_closure.py) with main's; while they differ, a FAIL can only mean "main's code changed",
so it is INCONCLUSIVE with both closure hashes in the verdict (the PR times out as jr-timeout and is regenerated
after the tag moves). A PASS stays a PASS: the reviewed tag code re-derived the same value.

    python3 scripts/check_claims.py                  # recipes the branch adds/changes vs origin/main
    python3 scripts/check_claims.py --all            # every build-target recipe in the catalog
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "jr"), str(REPO / "apps" / "core" / "src"), str(REPO / "scripts")]

import claims_pio_sources as src  # noqa: E402
import trusted_closure  # noqa: E402

PASS, FAIL, INCONCLUSIVE = "PASS", "FAIL", "INCONCLUSIVE"
_GITHUB = re.compile(r"^https?://github\.com/([^/\s]+)/([^/\s#?]+)")


def check_recipe(recipe: dict, firmware: dict, catalog: dict, http, platform_index, workdir=None, names=None) -> dict:
    """{"id", "verdict", "reasons"} for one build-target recipe."""
    reasons, rid = [], recipe.get("id")
    claim = recipe.get("claim") or {}
    if recipe.get("status") != "build-target":
        reasons.append(f"status is {recipe.get('status')!r}, not build-target")
    if "flash" in recipe:
        reasons.append("a build-target never carries flash")
    try:
        slug, sha, env = claim["repo"]["slug"], claim["sha"], claim["env"]
        meta = http.json(f"https://api.github.com/repos/{slug}")
        if meta.get("id") != claim["repo"]["id"]:
            reasons.append(f"repo id: {slug} is {meta.get('id')}, the claim says {claim['repo']['id']}")
        m = _GITHUB.match(str(firmware.get("url") or ""))
        if not m:
            reasons.append(f"repo id: firmware {firmware.get('id')} has no github.com url")
        else:
            fw = http.json(f"https://api.github.com/repos/{m.group(1)}/{m.group(2).removesuffix('.git')}")
            if fw.get("id") != claim["repo"]["id"]:
                reasons.append(f"repo id: firmware {firmware.get('id')} is repo {fw.get('id')}, the claim's is {claim['repo']['id']}")
        with tempfile.TemporaryDirectory(prefix="check-claims-") as tmp:
            try:
                again = src.claim_for(http, slug, sha, env, platform_index, Path(workdir or tmp) / "tree")
            except ValueError as e:
                again = None
                reasons.append(f"env {env} is refused at {sha[:7]}: {e}")
        if again is not None:
            for key in ("board_id", "platformio_version", "files", "sections"):
                if again[key] != claim.get(key):
                    label = "platformio version" if key == "platformio_version" else key.replace("_id", "")
                    reasons.append(f"{label} differs: recorded {claim.get(key)!r:.120}, re-derived {again[key]!r:.120}")
            for key in ("spec", "package_digest", "manifest_digest"):
                if again["platform"][key] != (claim.get("platform") or {}).get(key):
                    label = {"package_digest": "package", "manifest_digest": "manifest", "spec": "platform"}[key]
                    reasons.append(f"{label} digest/spec differs: recorded {(claim.get('platform') or {}).get(key)!r}, re-derived {again['platform'][key]!r}")
        page = src.board_for(claim.get("board_id"), (claim.get("platform") or {}).get("manifest_digest"), catalog)
        if page != recipe.get("board"):
            reasons.append(f"board page: the definition links to {page!r}, the recipe names {recipe.get('board')!r}")
        other = src.product_conflict(claim.get("env"), recipe.get("board"), names) if names is not None else None
        if other:
            reasons.append(f"product name: env {claim.get('env')!r} names {other!r}, not the generic option on {recipe.get('board')!r}")
    except src.Unreadable as e:
        return {"id": rid, "verdict": INCONCLUSIVE, "reasons": reasons + [str(e)]}
    except (KeyError, TypeError) as e:
        reasons.append(f"claim is malformed: {e!r}")
    return {"id": rid, "verdict": FAIL if reasons else PASS, "reasons": reasons}


# The trusted gate reads its human-only file itself (2026-11-28): never through the producer module, which a
# machine-merged PR may change. The producer reads the same file (jr/board_backfill.GATED_FIELDS).
BACKFILL_FIELDS = tuple(json.loads((REPO / "jr" / "gated_fields.json").read_text(encoding="utf-8"))["fields"])
# The one gated field no vendor page grounds (2026-12-16): the linker (jr/platformio_link.py) re-derives it from MAIN's
# catalog (`data_dir`) and the pinned registry manifests, one citation per manifest it links.
PIO_FIELD = "platformio_definitions"


def _photo_claim(fb: dict, fh: dict) -> bool:
    """`fh` puts a photo into an `images` block `fb` has without one (2026-12-05: 60 boards carry only a pinout)."""
    return (isinstance(fb.get("images"), dict) and isinstance(fh.get("images"), dict)
            and not fb["images"].get("photo") and bool(fh["images"].get("photo")))


def added_fields(fb: dict, fh: dict) -> list:
    """The fields `fh` adds to `fb`: its new keys, and `images` when it puts a photo into a block `fb` has without one.
    The one rule for what a backfill adds: this gate judges it, and the merger (scripts/data_merge.py) counts and
    confirms deployed exactly it."""
    return [k for k in fh if (k not in fb or (k == "images" and _photo_claim(fb, fh))) and k != "sources"]


def check_board_backfill(base_text: str, head_text: str, data_dir: Path, fetch, today: str,
                         rederive_main=None, manifests=None) -> dict | None:
    """The backfill verdict for one board.md change, or None when it adds no gated field (not a backfill claim). The
    verdict's `fields` are the gated fields it judged.

    This checkout's resolver (the tag, in CI) is the authority for every field it re-derives. A gated field it OMITS (an
    extractor the tag does not hold yet) is re-derived by `rederive_main(base_text)` (main's resolver, main_rederiver)
    when one is given, and passes only on main's value AND citation (2026-12-12: "ALL MUST BE AUTONOMOUS"; a new
    extractor's values no longer wait for a person to move the tag). Main is never asked about a field the tag covers.

    `platformio_definitions` (PIO_FIELD) is re-derived by this checkout's linker on `data_dir`, main's catalog, so the
    evidence is main's records, never the PR's; its citations are exactly the manifests the linker cites, in order.
    `manifests` (tests) replaces the pinned tarballs; unreadable manifests are INCONCLUSIVE, never a PASS."""
    import hashlib
    import board_backfill
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    fb, body_b = parse_frontmatter_text(base_text)
    fh, body_h = parse_frontmatter_text(head_text)
    # A photo into an `images` block that has none is the gated claim `images`, judged here even when something else
    # in the block changed too (that part then fails below).
    only_photo = _photo_claim(fb, fh) and {k: v for k, v in fh["images"].items() if k != "photo"} == fb["images"]
    added = added_fields(fb, fh)
    gated = [k for k in added if k in BACKFILL_FIELDS]
    if not gated:
        return None
    rid = fh.get("id") or fb.get("id")
    reasons, notes = [], []
    changed = sorted(k for k in fb if k != "sources" and fh.get(k) != fb.get(k) and not (k == "images" and only_photo))
    if changed:
        reasons.append(f"existing field changed or removed: {', '.join(changed)}")
    ungated = [k for k in added if k not in BACKFILL_FIELDS]
    if ungated:
        reasons.append(f"field not under the backfill gate: {', '.join(ungated)}")
    if (body_b or "").strip() != (body_h or "").strip():
        reasons.append("body changed")
    src_b, src_h = list(fb.get("sources") or []), list(fh.get("sources") or [])
    extra = src_h[len(src_b):]
    if src_h[:len(src_b)] != src_b:
        reasons.append("an existing citation was altered or removed")
    vendor = [f for f in gated if f != PIO_FIELD]
    pio, pio_sources = None, {}
    if PIO_FIELD in gated:
        import platformio_link
        try:
            m = manifests
            if m is None:
                m, pio_sources = platformio_link.fetch_cached()
        except platformio_link.Unreadable as e:
            return {"verdict": FAIL if reasons else INCONCLUSIVE, "id": rid, "fields": gated,
                    "reasons": reasons + [f"{PIO_FIELD}: registry manifests unreadable: {e}"]}
        pio = platformio_link.derive(rid, Path(data_dir), m) or ([], [])
    n_pio = (len(pio[1]) or sum(1 for s in extra if s.get("field") == PIO_FIELD)) if pio is not None else 0
    if sorted(str(s.get("field")) for s in extra) != sorted(vendor + [PIO_FIELD] * n_pio):
        reasons.append(f"citations added ({[s.get('field') for s in extra]}) do not match the fields added ({gated})")
    if pio is not None:
        entries, urls = pio
        if not entries:
            reasons.append(f"{PIO_FIELD}: the re-derivation omits it (the linker links no definition to {rid} on "
                           "main's catalog)")
        else:
            if fh.get(PIO_FIELD) != entries:
                reasons.append(f"{PIO_FIELD}: recorded {fh.get(PIO_FIELD)!r} differs from the re-derived {entries!r}")
            cited = [s.get("url") for s in extra if s.get("field") == PIO_FIELD]
            if cited != urls:
                reasons.append(f"{PIO_FIELD}: cited {cited} are not the linker's manifests {urls}")
        notes += [f"source sha256 {h} {u}" for u, h in sorted(pio_sources.items())]
    if not vendor:
        return {"verdict": FAIL if reasons else PASS, "id": rid, "fields": gated, "reasons": reasons + notes}
    hashes = {}

    def fetch_rec(url):
        r = fetch(url)
        if r.get("ok") and isinstance(r.get("text"), str):
            hashes[url] = hashlib.sha256(r["text"].encode("utf-8")).hexdigest()
        return r
    with tempfile.TemporaryDirectory(prefix="bf-") as tmp:
        path = Path(tmp) / "board.md"
        path.write_text(base_text, encoding="utf-8")
        entry = board_backfill.backfill_board(path, Path(data_dir), fetch_rec, today, write=False)
    values = entry.get("values") or {}
    unread = entry.get("status") == "skipped" and not hashes
    main = rederive_main(base_text) if rederive_main is not None and any(f not in values for f in vendor) else None
    main_values = (main.get("values") if isinstance(main, dict) and isinstance(main.get("values"), dict) else None) or {}
    if unread and not any(f in main_values for f in vendor):
        return {"verdict": INCONCLUSIVE, "id": rid, "fields": gated,
                "reasons": [f"source unreadable: {entry.get('reason') or entry.get('url')}"]}
    for f in vendor:
        src = entry
        if f not in values and f in main_values:
            src = main
            reasons_note = f"{f}: re-derived by main's code (the tag's omits it)"
        if f not in (src.get("values") or {}):
            reasons.append(f"{f}: the re-derivation omits it ({entry.get('status')})")
        elif src["values"][f] != fh.get(f):
            who = "main's re-derived" if src is main else "the re-derived"
            reasons.append(f"{f}: recorded {fh.get(f)!r} differs from {who} {src['values'][f]!r}")
        cited = [s.get("url") for s in extra if s.get("field") == f]
        if cited and cited[0] != src.get("url"):
            reasons.append(f"{f}: cited URL {cited[0]} is not the resolver's {src.get('url')}")
        if src is main:
            notes.append(reasons_note)
    verdict = FAIL if reasons else PASS
    return {"verdict": verdict, "id": rid, "fields": gated,
            "reasons": reasons + notes + [f"source sha256 {h} {u}" for u, h in sorted(hashes.items())]}


# main_rederiver's child: main's resolver on the pre-change board, one JSON line out. It imports ONLY main's checkout
# (python -I: no PYTHONPATH, no user site) and runs with no credentials in its environment.
_MAIN_CHILD = """
import json, sys
from pathlib import Path
root, board, data, today = sys.argv[1:5]
sys.path[:0] = [root + "/jr", root + "/scripts", root + "/apps/core/src"]
import board_backfill
e = board_backfill.backfill_board(Path(board), Path(data), board_backfill.default_fetch, today, write=False)
print(json.dumps(e, default=str))
"""


def main_rederiver(main_root: Path, data_dir: Path, today: str, timeout: int = 300):
    """`rederive_main` for check_board_backfill: main's checkout re-derives the pre-change board in a child process
    (`python -I`, an environment of PATH, LANG and a throwaway HOME only: no token, no key), returning its entry, or None
    when the child fails, times out or prints no JSON (the field then stays omitted). Both paths are resolved here:
    CI passes a relative `--state-root main`, and the child runs in a throwaway directory (#2749 review)."""
    import os
    main_root, data_dir = Path(main_root).resolve(), Path(data_dir).resolve()

    def rederive(base_text: str):
        with tempfile.TemporaryDirectory(prefix="bf-main-") as tmp:
            board = Path(tmp) / "board" / "board.md"
            board.parent.mkdir()
            board.write_text(base_text, encoding="utf-8")
            env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "HOME": tmp}
            try:
                r = subprocess.run([sys.executable, "-I", "-c", _MAIN_CHILD, str(main_root), str(board), str(data_dir),
                                    today], capture_output=True, text=True, env=env, timeout=timeout, cwd=tmp)
            except (OSError, subprocess.TimeoutExpired):
                return None
        if r.returncode != 0:
            return None
        for line in reversed((r.stdout or "").splitlines()):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            return e if isinstance(e, dict) else None
        return None
    return rederive


def _board_targets(base: str, pr_dir: Path) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=M", f"{base}...HEAD", "--", "data/boards"],
                         cwd=pr_dir, capture_output=True, text=True, check=True).stdout.split()
    return [p for p in out if p.endswith("board.md")]


def _catalog(data_dir: Path) -> tuple[dict, dict]:
    from esp_atlas_core.frontmatter import iter_data_files, parse_frontmatter
    boards, firmware = {}, {}
    for kind, path in iter_data_files(data_dir):
        if kind in ("board", "firmware"):
            fm, _ = parse_frontmatter(path)
            if kind == "board" and fm.get("platformio_definitions"):
                boards[fm["id"]] = fm["platformio_definitions"]
            if kind == "firmware":
                firmware[fm["id"]] = fm
    return boards, firmware


def _targets(all_: bool, base: str, pr_dir: Path) -> list[Path]:
    if all_:
        return sorted((pr_dir / "data" / "recipes").glob("*/recipe.md"))
    out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AM", f"{base}...HEAD", "--", "data/recipes"],
                         cwd=pr_dir, capture_output=True, text=True, check=True).stdout.split()
    return [pr_dir / p for p in out if p.endswith("recipe.md")]


def apply_skew(results: list[dict], skew: dict | None) -> list[dict]:
    """FAIL -> INCONCLUSIVE while the checker's closure differs from main's (see the module docstring)."""
    if not skew or not skew.get("differ"):
        return results
    note = (f"checker skew: the tag's code (closure {skew['own']}) differs from main's (closure {skew['main']}) in "
            f"{', '.join(skew['differ'])}; main produced this value, the tag re-derived it: re-judged after the tag moves")
    return [{**r, "verdict": INCONCLUSIVE, "reasons": [*r["reasons"], note]} if r["verdict"] == FAIL else r
            for r in results]


def main(argv=None) -> int:
    from esp_atlas_core.frontmatter import parse_frontmatter
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--data-dir", default=None, help="catalog the board links are read from (default: the state root's)")
    ap.add_argument("--pr-dir", default=str(REPO), help="checkout whose recipes and firmware are judged (CI: the PR, as data)")
    ap.add_argument("--state-root", default=None,
                    help="main's checkout (CI): its catalog, and the closure this checker's skew is measured against")
    args = ap.parse_args(argv)
    state = Path(args.state_root) if args.state_root else None
    args.data_dir = args.data_dir or str((state or REPO) / "data")
    skew = trusted_closure.verdict_skew("scripts/check_claims.py", REPO, trusted_closure.read_dir(state)) if state else None
    if skew:
        print(f"checker closure {skew['own']} {'=' if not skew['differ'] else '!='} main {skew['main']}"
              + (f" ({len(skew['differ'])} differ: {', '.join(skew['differ'])})" if skew["differ"] else ""))
    boards, _ = _catalog(Path(args.data_dir))
    names = src.product_names(Path(args.data_dir))
    _, firmware = _catalog(Path(args.pr_dir) / "data")
    http, index = src.Http(), None
    index = src.PlatformIndex(http)
    results = []
    for path in _targets(args.all, args.base, Path(args.pr_dir)):
        fm, _ = parse_frontmatter(path)
        if fm.get("status") != "build-target" and "claim" not in fm:
            continue
        results.append(check_recipe(fm, firmware.get(fm.get("firmware")) or {}, boards, http, index, names=names))
    backfills = []
    if not args.all:
        import datetime as _dt
        import board_backfill
        pr = Path(args.pr_dir)
        mb = subprocess.run(["git", "merge-base", args.base, "HEAD"], cwd=pr, capture_output=True, text=True).stdout.strip()
        heads = {k: subprocess.run(["git", "rev-parse", "HEAD"], cwd=d, capture_output=True, text=True).stdout.strip()
                 for k, d in (("HEAD", pr), ("checker", REPO))}      # 2026-11-27: printed 'checker=checker' before
        print(f"binding: pr_head={heads['HEAD']} base={mb or '?'} checker={heads['checker']}")
        # a field the tag's resolver omits is re-derived by main's (--state-root), never by the PR's
        rederive_main = main_rederiver(state, Path(args.data_dir), _dt.date.today().isoformat()) if state else None
        for rel in _board_targets(args.base, pr):
            base_text = subprocess.run(["git", "show", f"{mb}:{rel}"], cwd=pr, capture_output=True, text=True).stdout
            r = check_board_backfill(base_text, (pr / rel).read_text(encoding="utf-8"), Path(args.data_dir),
                                     board_backfill.default_fetch, _dt.date.today().isoformat(),
                                     rederive_main=rederive_main)
            if r is not None:
                backfills.append(r)
    results, backfills = apply_skew(results, skew), apply_skew(backfills, skew)
    for r in results + backfills:
        print(f"{r['verdict']:12s} {r['id']}" + "".join(f"\n    {x}" for x in r["reasons"]))
    counts = {v: sum(1 for r in results + backfills if r["verdict"] == v) for v in (PASS, FAIL, INCONCLUSIVE)}
    print(f"\n{len(results)} build-target recipe(s), {len(backfills)} backfilled board(s): {counts[PASS]} PASS, "
          f"{counts[FAIL]} FAIL, {counts[INCONCLUSIVE]} INCONCLUSIVE")
    return 1 if counts[FAIL] else 3 if counts[INCONCLUSIVE] else 0


if __name__ == "__main__":
    sys.exit(main())
