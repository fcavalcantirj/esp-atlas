"""The hardware lab's never-ending loop on the runner (jr/lab/service.py). No model call anywhere: it takes jobs from
docs/lab/queue.json on main (written by the tick's feeder), runs each with jr/lab/run.py's fixed rules, and publishes
results as jr/lab-* PRs (jr/lab/publish.py) that data_merge re-checks from main's code. Human-only.

Each pass: JR_LAB=0 -> sleep; fast-forward the clone; try each stranded board's canary (its backup and parking image
check out, and the parking image boots) and un-strand it when it passes; pick the first queue item (`next_item`) for a
present board that is not stranded, whose recipe has no open lab PR and is neither parked nor already published; run
it; record (`record`); publish boots/broken and mark the item published. A refusal parks its item (a failed download
counts like an inconclusive run) or strands its board (no backup, no parking image) and waits BACKOFF_MIN. Errors back
off from BACKOFF_MIN to BACKOFF_MAX. An item after which the parking image did not boot again (`operator`) is parked
at once and strands its board with the item named: one strand per image, never PARK_AFTER runs (SPEC-coverage-
verification.md, amendment 2026-12-14). Once a person has put that board in download mode, its canary writes the
parking image back itself (at most once per RESTORE_EVERY per board) before judging it. State (stranded boards and
why, the last restore try, parked and published items, inconclusive counts) lives in the runner's state directory,
never in the repo.
Started by a systemd user service (RUNNER-STEPS, untracked).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

JR = Path(__file__).resolve().parents[1]
if str(JR) not in sys.path:
    sys.path.insert(0, str(JR))

from lab import boards as lab_boards  # noqa: E402

IDLE_SECONDS = 900
BACKOFF_MIN, BACKOFF_MAX = 60, 3600
PARK_AFTER = 2
UNRESTORED = "left the board without its parking image"     # the strand reason the canary restores (nudge.py too)
RESTORE_EVERY = timedelta(hours=1)                           # one parking flash per board per hour: bounded wear
DEFAULT_STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "espatlas-jr" / "lab.json"


def next_item(queue: list, boards: dict, *, present: set, in_flight: set, state: dict, done: set = frozenset()):
    """(item, board entry) for the first queue item the lab can run now, or None. `done`: (recipe, sha256) pairs main
    already holds (feeder.done_on); the queue is only rewritten at 05Z, so a merged result must not run again (#2301).
    A (recipe, sha256) this service already published waits for its PR, whatever the PR listing says (#2338)."""
    by_board = {b["board"]: b for b in boards.get("boards") or []}
    stranded, parked = state.get("stranded") or {}, state.get("parked") or {}
    published = state.get("published") or {}
    for item in queue:
        b = by_board.get(item.get("board"))
        if b is None or b["serial"] not in present or b["serial"] in stranded:
            continue
        if (item["recipe"], item["sha256"]) in done:
            continue
        if item["recipe"] in in_flight or item["sha256"] in (parked.get(item["recipe"]), published.get(item["recipe"])):
            continue
        if stranded_image(item) in (state.get("stranded_images") or []):
            continue
        return item, b
    return None


def stranded_image(item: dict) -> str:
    """The one-strand key: the board and the image's digest, whatever recipe names those bytes (two recipes of one
    board may ship the same app, and the lab composes it into that board's one parking image)."""
    return f"{item['board']}@{item['sha256']}"


def record(state: dict, item: dict, res: dict, *, serial: str, now: str) -> None:
    v = res.get("verdict")
    inc = state.setdefault("inconclusive", {})
    if v == "needs_operator" or (v == "refused" and res.get("refusal") == "board"):
        state.setdefault("stranded", {})[serial] = now
        state.setdefault("stranded_why", {})[serial] = str(res.get("reason") or "")[:200]
    elif v == "inconclusive" or (v == "refused" and res.get("refusal") == "fetch"):
        key = f"{item['recipe']}@{item['sha256']}"
        inc[key] = inc.get(key, 0) + 1
        if inc[key] >= PARK_AFTER:
            state.setdefault("parked", {})[item["recipe"]] = item["sha256"]
    elif v == "refused":                    # these bytes fail a fixed check: the same answer until they change
        state.setdefault("parked", {})[item["recipe"]] = item["sha256"]
    elif v in ("boots", "broken"):
        inc.pop(f"{item['recipe']}@{item['sha256']}", None)
    op = res.get("operator") or (res.get("result") or {}).get("operator")
    if op:                                  # parking did not come back after these bytes: one strand per image
        state.setdefault("parked", {})[item["recipe"]] = item["sha256"]
        images = state.setdefault("stranded_images", [])     # every image that stranded it, across releases
        if stranded_image(item) not in images:
            images.append(stranded_image(item))
        state.setdefault("stranded", {})[serial] = now
        why = f"{item['recipe']} {UNRESTORED}: {op}"
        state.setdefault("stranded_why", {})[serial] = why[:200]
    state["last"] = {"recipe": item["recipe"], "verdict": v, "at": now, "reason": str(res.get("reason") or "")[:200]}


def mark_published(state: dict, item: dict) -> None:
    """Its result is on a lab PR: these bytes are answered until a new release (main's result retires them for good)."""
    state.setdefault("published", {})[item["recipe"]] = item["sha256"]


def canary_ok(lab, state: dict | None = None, *, now=None, save=None) -> bool:
    """A stranded board could run an item again: its full-flash backup and parking image pass run.py's checks (a
    board refusal strands it too), and the parking image boots (a reset and a capture, no flash). A board an item
    left without its parking image (UNRESTORED) gets the parking image written back first (run.py's _restore: the
    ladder, the flash, the capture), at most once per RESTORE_EVERY (`restore_tried`); a person has to put it in
    download mode for that flash to reach it, and the nudge says how. `now` is a datetime or a clock (a callable
    returning one), read when the restore is tried: the hour counts from the flash, not from the pass that led to
    it, and its stamp is rounded up to the second, never down, so the next try is never sooner than RESTORE_EVERY.
    The stamp is renewed as the parking flash starts and once it returns (the ladder before it may take a while), so
    the hour counts from the last write. `save` writes the state to disk: the try is saved before the ladder and at
    each renewal, so a restart mid-flash cannot flash the board again within the hour."""
    serial = lab.b["serial"]
    if not lab.fx.backup_ok(serial, lab.b["backup_sha256"]):
        return False
    park, _why = lab._image(lab.b["parking"]["url"], lab.b["parking"]["sha256"])
    if park is None:
        return False
    st = state if state is not None else {}
    tried = (st.get("restore_tried") or {}).get(serial)
    at = now() if callable(now) else now
    if at is not None and UNRESTORED in str((st.get("stranded_why") or {}).get(serial) or "") and (
            tried is None or at - datetime.fromisoformat(tried.replace("Z", "+00:00")) >= RESTORE_EVERY):

        def reserve(at=None):
            at = at or (now() if callable(now) else now)
            stamp = (at.replace(microsecond=0) + (timedelta(seconds=1) if at.microsecond else timedelta(0))
                     ).strftime("%Y-%m-%dT%H:%M:%SZ")
            if st.get("restore_tried", {}).get(serial) != stamp:
                st.setdefault("restore_tried", {})[serial] = stamp
                if save is not None:
                    save()
        reserve(at)
        lab.work.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="lab-restore-", dir=lab.work))
        try:
            path = tmp / "parking.bin"
            path.write_bytes(park)
            del park
            ok, _why = lab._canary(*lab._restore(path, reserve))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)                  # never keep a .bin
        return bool(ok)
    ok, _why = lab._canary(*lab._boot())
    return bool(ok)


def pause(outcome: str, backoff: int) -> int:
    """Seconds before the next pass: an error backs off, nothing to do idles, a refusal waits BACKOFF_MIN (its item is
    parked or counted, or its board stranded, so the next pass moves on), a run goes straight to the next item."""
    if outcome == "error":
        return backoff
    if outcome in ("idle", "off"):
        return IDLE_SECONDS
    return BACKOFF_MIN if outcome == "refused" else 5


def unstrand(state: dict, serial: str) -> None:
    (state.get("stranded") or {}).pop(serial, None)
    (state.get("stranded_why") or {}).pop(serial, None)


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True, timeout=120).stdout.strip()


def in_flight_recipes(gh=_gh) -> set:
    """Recipes with an open jr/lab-* PR, from the PR listing (not the search index, which lags a fresh PR)."""
    prs = json.loads(gh("pr", "list", "--state", "open", "--limit", "1000", "--json", "headRefName,title") or "[]")
    return {p["title"].split()[1] for p in prs if p["headRefName"].startswith("jr/lab-")
            and p["title"].startswith("lab: ") and len(p["title"].split()) > 1}


def one_pass(clone: Path, state: dict, env: dict, *, now: datetime, save=None, clock=None) -> str:
    """`now` stamps the pass; `clock` (default: the system's UTC clock) times a stranded board's restore when it is
    tried, minutes into the pass when another board's restore came first."""
    from lab import feeder, publish, run
    clock = clock or (lambda: datetime.now(timezone.utc))
    if str(env.get("JR_LAB", "")).strip() == "0":
        return "off"
    subprocess.run(["git", "-C", str(clone), "pull", "-q", "--ff-only"], capture_output=True, text=True, check=True)
    doc = lab_boards.load(clone / "jr" / "lab_boards.json")
    queue = (_load(clone / "docs" / "lab" / "queue.json").get("items")) or []
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    serial_dir = Path(env.get("JR_LAB_SERIAL_DIR") or "/dev/serial/by-id")
    present = {b["serial"] for b in doc["boards"] if (serial_dir / b["port_by_id"]).exists()}
    work = Path(env.get("JR_LAB_WORK") or tempfile.gettempdir()) / "jr-lab"
    for b in doc["boards"]:
        if b["serial"] in (state.get("stranded") or {}) and b["serial"] in present:
            fx = run.RealEffects(env, chip=lab_boards.chip_name(b), serial=b["serial"])
            lab = run.Lab(b, effects=fx, out=work / "o", work=work, env=env)
            if canary_ok(lab, state, now=clock, save=save):
                unstrand(state, b["serial"])
    pick = next_item(queue, doc, present=present, in_flight=in_flight_recipes(), state=state, done=feeder.done_on(clone))
    if pick is None:
        return "idle"
    item, b = pick
    out = Path(tempfile.mkdtemp(prefix="lab-out-", dir=work.parent if work.parent.exists() else None))
    fx = run.RealEffects(env, chip=lab_boards.chip_name(b), serial=b["serial"])
    lab = run.Lab(b, effects=fx, out=out, work=work, env=env)
    res = lab.run_item(item, run_id=now.strftime("%Y%m%dT%H%M%SZ"))
    record(state, item, res, serial=b["serial"], now=stamp)
    if res["verdict"] in ("boots", "broken") and res.get("result"):
        try:
            res["pr"] = publish.publish(clone, out, res["result"], now=stamp, gh=_gh, env={})
            mark_published(state, item)
        except publish.RailConflict as e:
            state.setdefault("parked", {})[item["recipe"]] = item["sha256"]
            res["pr"] = f"not published: {e}"
    print(json.dumps({"at": stamp, "recipe": item["recipe"], "verdict": res["verdict"], "pr": res.get("pr"),
                      "reason": res.get("reason")}, sort_keys=True), flush=True)
    return res["verdict"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--clone", type=Path, required=True, help="the self-updating clone on main")
    ap.add_argument("--state", type=Path, default=DEFAULT_STATE)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args(argv)
    backoff = BACKOFF_MIN
    while True:
        state = _load(a.state)
        try:
            outcome = one_pass(a.clone, state, dict(os.environ), now=datetime.now(timezone.utc),
                               save=lambda: _save(a.state, state))
            backoff = BACKOFF_MIN
        except Exception as e:  # noqa: BLE001 — the loop never dies; it backs off and says why
            print(json.dumps({"error": f"{type(e).__name__}: {e}"[:300], "backoff": backoff}), flush=True)
            outcome = "error"
        _save(a.state, state)
        if a.once:
            return 0 if outcome != "error" else 1
        time.sleep(pause(outcome, backoff))
        if outcome == "error":
            backoff = min(backoff * 2, BACKOFF_MAX)


if __name__ == "__main__":
    sys.exit(main())
