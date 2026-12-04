"""The hardware lab's queue (jr/lab/feeder.py): deterministic rules, no model call. Written by the tick into
docs/lab/queue.json (tick bookkeeping); read by the lab service on the runner.

For each recipe on a board listed in jr/lab_boards.json, the firmware's latest GitHub release:
  1. its `.bin` assets whose first bytes are a merged image for the board's chip (0xE9 + the chip id at 0x0, the
     partition table magic 0xAA50 at 0x8000), read with two small range requests (`probe`); a probe that could not
     read an asset makes the whole release inconclusive for this feed (`asset_unreadable`: no pick, not cached, probed
     again at the next feed), so a flaky request never turns another board's image into the only candidate;
  2. more than one -> keep those whose name (separators dropped, lowercased) holds one of the board's `asset_words`;
  3. dedupe by GitHub's own sha256 `digest`;
  4. exactly one -> a queue item (offset 0x0); otherwise a refusal with its reason: no_asset, app_only,
     no_image_for_chip, ambiguous_board, ambiguous_variants, no_digest, release_unreadable, asset_unreadable.
A (recipe, sha256) with a lab result on main, or equal to the recipe's own `tested.sha256`, is done and not queued; a
newer release queues the recipe again. An unchanged release reuses the previous decision (no probe). Queue order:
the first screen's demand order when given, then GitHub stars, then the recipe id.
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RELPATH = "docs/lab/queue.json"
REPO = Path(__file__).resolve().parents[2]
CHIP_ID = {"esp32": 0x0000, "esp32-s2": 0x0002, "esp32-c3": 0x0005, "esp32-s3": 0x0009, "esp32-c2": 0x000C,
           "esp32-c6": 0x000D, "esp32-h2": 0x0010, "esp32-p4": 0x0012, "esp32-c5": 0x0017}
_SEP = re.compile(r"[-_. ]")
TRANSIENT = {"release_unreadable", "asset_unreadable"}                # never reused: the next feed tries again


def _norm(name: str) -> str:
    return _SEP.sub("", name.lower())


def pick(assets: list, board: dict, probe) -> tuple[dict | None, str | None]:
    """(the one asset to test, None) or (None, the refusal reason)."""
    chip = CHIP_ID.get(board["soc"])
    bins = [a for a in assets or [] if str(a.get("name", "")).lower().endswith(".bin")]
    if not bins:
        return None, "no_asset"
    kinds = {a["name"]: probe(a["browser_download_url"]) for a in bins}
    if any(k[0] == "unreadable" for k in kinds.values()):
        return None, "asset_unreadable"
    merged = [a for a in bins if kinds[a["name"]] == ("merged", chip)]
    if not merged:
        return None, "app_only" if any(k == ("app", chip) for k in kinds.values()) else "no_image_for_chip"
    if len(merged) > 1:
        words = [_norm(w) for w in board.get("asset_words") or []]
        named = [a for a in merged if any(w and w in _norm(a["name"]) for w in words)]
        if not named:
            return None, "ambiguous_board"
        merged = named
    by_digest = {}
    for a in merged:
        by_digest.setdefault(a.get("digest") or a["name"], a)
    if len(by_digest) != 1:
        return None, "ambiguous_variants"
    a = next(iter(by_digest.values()))
    if not str(a.get("digest") or "").startswith("sha256:"):
        return None, "no_digest"
    return a, None


def build_queue(*, recipes: list, boards: dict, repos: dict, stars: dict, results: set, previous: dict | None,
                releases, probe, now: datetime, order: list | None) -> dict:
    stamp = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    listed = {b["board"]: b for b in boards.get("boards") or []}
    prev_items = {i["recipe"]: i for i in (previous or {}).get("items") or []}
    prev_refused = {r["recipe"]: r for r in (previous or {}).get("refused") or []}
    items, refused = [], []
    for r in recipes:
        board = listed.get(r.get("board"))
        repo = repos.get(r.get("firmware"))
        if board is None or not repo:
            continue
        rel = releases(repo)
        if not rel or not rel.get("tag_name"):
            refused.append({"recipe": r["id"], "release": None, "reason": "release_unreadable"})
            continue
        tag = rel["tag_name"]
        old = prev_items.get(r["id"])
        if old and old.get("release") == tag:
            item, why = {**old, "version": tag}, None                  # an item queued before `version` existed
        elif prev_refused.get(r["id"], {}).get("release") == tag and prev_refused[r["id"]]["reason"] not in TRANSIENT:
            item, why = None, prev_refused[r["id"]]["reason"]
        else:
            asset, why = pick(rel.get("assets") or [], board, probe)
            item = None if asset is None else {
                "recipe": r["id"], "board": r["board"], "firmware": r["firmware"], "repo": repo, "release": tag,
                "asset_name": asset["name"], "asset_url": asset["browser_download_url"],
                "sha256": asset["digest"].split(":", 1)[1], "offset": "0x0", "queued_at": stamp,
                "version": tag}                                        # jr/lab/run.py writes it into the result
        if item is None:
            refused.append({"recipe": r["id"], "release": tag, "reason": why})
            continue
        tested = r.get("tested") or {}
        if (r["id"], item["sha256"]) in results or tested.get("sha256") == item["sha256"]:
            continue
        items.append(item)
    rank = {fw: i for i, fw in enumerate(order or [])}
    items.sort(key=lambda i: (rank.get(i["firmware"], len(rank)), -int(stars.get(i["firmware"]) or 0), i["recipe"]))
    refused.sort(key=lambda x: x["recipe"])
    return {"generated_at": stamp, "items": items, "refused": refused}


def write(path: Path, queue: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {k: v for k, v in queue.items() if k != "generated_at"}       # unchanged content -> unchanged file
    path.write_text(json.dumps(body, indent=1, sort_keys=True) + "\n", encoding="utf-8")


# --- the real inputs (the tick passes them) ---------------------------------------------------------------------
def probe_http(url: str) -> tuple[str, int | None]:
    """('merged'|'app'|'other'|'unreadable', chip id) from two range requests on an allowlisted release asset."""
    from esp_atlas_core.flash import is_allowed_bin_url
    if not is_allowed_bin_url(url):
        return "unreadable", None

    def rng(start: int, n: int) -> bytes | None:
        req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{start + n - 1}", "User-Agent": "espatlas-jr-lab"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read(n) if is_allowed_bin_url(resp.geturl()) else None
        except OSError:
            return None
    head, table = rng(0, 16), rng(0x8000, 2)
    if not head:
        return "unreadable", None
    if head[0] != 0xE9:
        return "other", None
    if table is None or len(head) < 14:
        return "unreadable", None                                # a failed read is not "no partition table"
    return ("merged" if table == b"\xaa\x50" else "app"), int.from_bytes(head[12:14], "little")


FEED_HOUR = 5        # once a UTC day (and whenever the queue file is missing)


def _releases_gh(repo: str) -> dict | None:
    import subprocess
    p = subprocess.run(["gh", "api", f"repos/{repo}/releases/latest"], capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        return None
    try:
        return json.loads(p.stdout)
    except ValueError:
        return None


def _inputs(root: Path) -> dict:
    """main's facts: recipes, the lab's boards, each firmware's repo and stars, the lab's results, the demand order."""
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    recipes, repos, stars, results = [], {}, {}, set()
    for p in sorted((root / "data" / "recipes").glob("*/recipe.md")):
        fm = parse_frontmatter_text(p.read_text(encoding="utf-8"))[0] or {}
        recipes.append({"id": fm.get("id"), "board": fm.get("board"), "firmware": fm.get("firmware"),
                        "tested": fm.get("tested")})
    for p in sorted((root / "data" / "firmware").glob("*/signals.json")):
        try:
            repo = json.loads(p.read_text(encoding="utf-8")).get("repo")
        except ValueError:
            continue
        if repo:
            repos[p.parent.name] = repo
        fw = p.parent / "firmware.md"
        if fw.exists():
            stars[p.parent.name] = ((parse_frontmatter_text(fw.read_text(encoding="utf-8"))[0] or {}).get("popularity") or {}).get("stars") or 0
    for p in sorted((root / "docs" / "lab").glob("*/*/result.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            results.add((d.get("recipe"), d.get("sha256")))
        except ValueError:
            continue
    order = None
    home = root / "docs" / "telemetry" / "home-order.json"
    if home.exists():
        try:
            doc = json.loads(home.read_text(encoding="utf-8"))
            order = [x.get("firmware") if isinstance(x, dict) else x for x in (doc.get("order") or doc.get("items") or [])]
        except (ValueError, AttributeError):
            order = None
    return {"recipes": recipes, "repos": repos, "stars": stars, "results": results, "order": order}


def done_on(root: Path) -> set:
    """(recipe, sha256) pairs main already holds: a lab result under docs/lab/, or a recipe's own tested.sha256. The
    service reads them from its freshly pulled clone, so a merged result retires its item before the next feed."""
    i = _inputs(Path(root))
    return set(i["results"]) | {(r["id"], r["tested"]["sha256"]) for r in i["recipes"]
                                if isinstance(r.get("tested"), dict) and r["tested"].get("sha256")}


def maybe_write(root: Path, now: datetime, *, dry_run: bool = False, releases=None, probe=None) -> bool:
    path = Path(root) / RELPATH
    if path.exists() and now.astimezone(timezone.utc).hour != FEED_HOUR:
        return False
    boards = json.loads((Path(root) / "jr" / "lab_boards.json").read_text(encoding="utf-8"))
    if not boards.get("boards"):
        return False                                             # no lab board yet: nothing to queue
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    q = build_queue(boards=boards, previous=previous, releases=releases or _releases_gh, probe=probe or probe_http,
                    now=now, **_inputs(Path(root)))
    before = path.read_text(encoding="utf-8") if path.exists() else None
    if dry_run:
        return True
    write(path, q)
    return path.read_text(encoding="utf-8") != before
