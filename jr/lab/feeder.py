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
On a board whose entry opts in with `compose_apps` (SPEC-coverage-verification.md, amendment 2026-12-14), a release whose
only images for the chip are app images goes through the same steps 2-4 over those apps and becomes a composed item
(`compose: "parking"`, `offset` = the start of the parking image's single app partition, read from its table with one
range request per feed); parking_unreadable and no_parking_slot refuse it until the next feed. Composed items come after
every merged item.
A (recipe, sha256) with a lab result on main, or equal to the recipe's own `tested.sha256`, is done and not queued; a
newer release queues the recipe again. An unchanged release reuses the previous decision (no probe); a refusal only
while the board's opt-in is the one it was decided with (a reusable refusal row carries `compose_apps: true` when it
was). Queue order:
the first screen's demand order when given, then GitHub stars, then the recipe id.
"""
from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RELPATH = "docs/lab/queue.json"
REPO = Path(__file__).resolve().parents[2]
CHIP_ID = {"esp32": 0x0000, "esp32-s2": 0x0002, "esp32-c3": 0x0005, "esp32-s3": 0x0009, "esp32-c2": 0x000C,
           "esp32-c6": 0x000D, "esp32-h2": 0x0010, "esp32-p4": 0x0012, "esp32-c5": 0x0017}
_SEP = re.compile(r"[-_. ]")
TRANSIENT = {"release_unreadable", "asset_unreadable",               # never reused: the next feed tries again
             "parking_unreadable", "no_parking_slot"}


def _norm(name: str) -> str:
    return _SEP.sub("", name.lower())


def pick(assets: list, board: dict, probe, slot=None) -> tuple[dict | None, str | None]:
    """(the one asset to test, None) or (None, the refusal reason). An app image on a board that opts in comes back with
    `compose: "parking"` and the slot's `offset`; `slot()` reads the parking image's app slot (None: unreadable)."""
    chip = CHIP_ID.get(board["soc"])
    bins = [a for a in assets or [] if str(a.get("name", "")).lower().endswith(".bin")]
    if not bins:
        return None, "no_asset"
    kinds = {a["name"]: probe(a["browser_download_url"]) for a in bins}
    if any(k[0] == "unreadable" for k in kinds.values()):
        return None, "asset_unreadable"
    merged = [a for a in bins if kinds[a["name"]] == ("merged", chip)]
    compose = False
    if not merged:
        apps = [a for a in bins if kinds[a["name"]] == ("app", chip)]
        if not apps:
            return None, "no_image_for_chip"
        if board.get("compose_apps") is not True:
            return None, "app_only"
        merged, compose = apps, True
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
    if compose:
        s = slot() if slot else None
        if s is None:
            return None, "parking_unreadable"
        if "offset" not in s:
            return None, "no_parking_slot"
        return {**a, "compose": "parking", "offset": f"{s['offset']:#x}"}, None
    return a, None


def build_queue(*, recipes: list, boards: dict, repos: dict, stars: dict, results: set, previous: dict | None,
                releases, probe, now: datetime, order: list | None, slot=None) -> dict:
    stamp = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    listed = {b["board"]: b for b in boards.get("boards") or []}
    slots: dict = {}

    def slot_of(board: dict):
        """The board's parking slot, read once per feed and only when a composed item needs it."""
        if board["board"] not in slots:
            url = (board.get("parking") or {}).get("url")
            slots[board["board"]] = slot(url) if (slot and url) else None
        return slots[board["board"]]

    def still_composable(board: dict, old: dict) -> bool:
        s = slot_of(board) if board.get("compose_apps") is True else None
        return bool(s and "offset" in s and f"{s['offset']:#x}" == old.get("offset"))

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
        old_why = prev_refused.get(r["id"], {}).get("reason")
        opted = board.get("compose_apps") is True
        # a refusal is the answer of pick() under the opt-in it was decided with (app_only without it, a reason over
        # the app images with it): reused only while that opt-in stands
        reusable_refusal = old_why not in TRANSIENT and prev_refused.get(r["id"], {}).get("compose_apps", False) is opted
        if old and old.get("release") == tag and (not old.get("compose") or still_composable(board, old)):
            item, why = {**old, "version": tag}, None                  # an item queued before `version` existed
        elif prev_refused.get(r["id"], {}).get("release") == tag and reusable_refusal:
            item, why = None, old_why
        else:
            asset, why = pick(rel.get("assets") or [], board, probe, slot=lambda b=board: slot_of(b))
            item = None if asset is None else {
                "recipe": r["id"], "board": r["board"], "firmware": r["firmware"], "repo": repo, "release": tag,
                "asset_name": asset["name"], "asset_url": asset["browser_download_url"],
                "sha256": asset["digest"].split(":", 1)[1], "offset": asset.get("offset", "0x0"), "queued_at": stamp,
                "version": tag,                                        # jr/lab/run.py writes it into the result
                **({"compose": asset["compose"]} if asset.get("compose") else {})}
        if item is None:
            mark = {"compose_apps": True} if opted and why not in TRANSIENT else {}       # a transient one is never reused
            refused.append({"recipe": r["id"], "release": tag, "reason": why, **mark})
            continue
        tested = r.get("tested") or {}
        if (r["id"], item["sha256"]) in results or tested.get("sha256") == item["sha256"]:
            continue
        items.append(item)
    rank = {fw: i for i, fw in enumerate(order or [])}
    items.sort(key=lambda i: (bool(i.get("compose")), rank.get(i["firmware"], len(rank)),
                              -int(stars.get(i["firmware"]) or 0), i["recipe"]))     # composed after every merged item
    refused.sort(key=lambda x: x["recipe"])
    return {"generated_at": stamp, "items": items, "refused": refused}


def write(path: Path, queue: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {k: v for k, v in queue.items() if k != "generated_at"}       # unchanged content -> unchanged file
    path.write_text(json.dumps(body, indent=1, sort_keys=True) + "\n", encoding="utf-8")


# --- the real inputs (the tick passes them) ---------------------------------------------------------------------
def _range(url: str, start: int, n: int) -> bytes | None:
    """n bytes from `start` of an allowlisted release asset (one range request), or None. The bytes count only when
    the answer says they start there: a 206 whose Content-Range begins at `start`, or a 200 (the whole file, the
    Range ignored) for `start` 0. A 200 for a later range would hand back the file's first bytes. A 206 counts only
    when it carries every byte its Content-Range declares (up to n): a body cut short is a failed read. It must
    declare the whole range asked for, unless its total length says the file ends sooner: a range cut short while
    the file goes on is not the bytes asked for (one byte of a two-byte table magic is no answer). A 416 (no
    byte of the range exists, RFC 9110 15.5.17) is b"": the file ends before `start`, unless its Content-Range says
    otherwise."""
    from esp_atlas_core.flash import is_allowed_bin_url
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{start + n - 1}", "User-Agent": "espatlas-jr-lab"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            if not is_allowed_bin_url(resp.geturl()):
                return None
            status, served = getattr(resp, "status", None), str(resp.headers.get("Content-Range") or "")
            if status == 200 and start == 0:
                return resp.read(n)
            got = re.fullmatch(rf"bytes {start}-(\d+)/(\d+|\*)", served.strip())
            if status != 206 or got is None or int(got[1]) < start:
                return None
            end, total = int(got[1]), got[2]
            if end < start + n - 1 and (total == "*" or end != int(total) - 1):
                return None
            data = resp.read(n)
            return data if len(data) == min(end - start + 1, n) else None
    except urllib.error.HTTPError as e:
        served = str((e.headers or {}).get("Content-Range") or "")
        length = re.fullmatch(r"bytes \*/(\d+)", served)
        if e.code == 416 and is_allowed_bin_url(e.geturl()) and (not served or (length and int(length[1]) <= start)):
            return b""
        return None
    except (OSError, http.client.HTTPException):                # IncompleteRead: a body cut short, a failed read
        return None


def probe_http(url: str) -> tuple[str, int | None]:
    """('merged'|'app'|'other'|'unreadable', chip id) from two range requests on an allowlisted release asset."""
    from esp_atlas_core.flash import is_allowed_bin_url
    if not is_allowed_bin_url(url):
        return "unreadable", None
    head, table = _range(url, 0, 16), _range(url, 0x8000, 2)
    if not head:
        return "unreadable", None
    if head[0] != 0xE9:
        return "other", None
    if table is None or len(head) < 14:
        return "unreadable", None                                # a failed read is not "no partition table"
    # b"" (a 416): the file ends before 0x8000, so it carries no table there
    return ("merged" if table == b"\xaa\x50" else "app"), int.from_bytes(head[12:14], "little")


def slot_http(url: str) -> dict | None:
    """The parking image's app slot: esp_image.app_slot of its table at 0x8000, read with one range request. None when
    the table could not be read."""
    import esp_image
    from esp_atlas_core.flash import is_allowed_bin_url
    if not is_allowed_bin_url(url):
        return None
    table = _range(url, esp_image.PARTITION_TABLE_OFFSET, esp_image.PARTITION_TABLE_MAX)
    return esp_image.app_slot(table) if table else None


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


def maybe_write(root: Path, now: datetime, *, dry_run: bool = False, releases=None, probe=None, slot=None) -> bool:
    path = Path(root) / RELPATH
    if path.exists() and now.astimezone(timezone.utc).hour != FEED_HOUR:
        return False
    boards = json.loads((Path(root) / "jr" / "lab_boards.json").read_text(encoding="utf-8"))
    if not boards.get("boards"):
        return False                                             # no lab board yet: nothing to queue
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    q = build_queue(boards=boards, previous=previous, releases=releases or _releases_gh, probe=probe or probe_http,
                    slot=slot or slot_http, now=now, **_inputs(Path(root)))
    before = path.read_text(encoding="utf-8") if path.exists() else None
    if dry_run:
        return True
    write(path, q)
    return path.read_text(encoding="utf-8") != before
