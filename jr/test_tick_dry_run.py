"""The dry-run is structurally read-only (jr/tick.py, jr/dry_run_tree.py).

Regression: run_tick(dry_run=True) used to run the stages against the real clone, and
jr/stage_backfill.py wrote board.md files and jr/board_cooldown.json straight into the checkout.
The old "writes nothing" test used an empty stage list, so it never ran the real backfill.

Here a temp checkout carries a GROUNDABLE board (an offline vendor page that yields a real
usb_serial + download_mode), a board whose page is unreachable (it would be cooled down), and an
existing jr/board_cooldown.json. The REAL hourly stage list runs (backfill included) on fake gh and
fake http. The dry-run must leave every byte of the checkout as it was and still list what a real
run would write; the same tick for real, on a copy, must write it (the fixture is groundable).

Run: cd jr && python3 -m pytest test_tick_dry_run.py -v
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

import board_backfill as bb
import publish
import tick
import tools
from budget import Budget
from test_tick import GAUGE, GUARD_OK, NO_DEMAND, NO_SNAPSHOT, NOW, gh_ok, git_ok

GROUNDABLE = "esp32-s3-devkit-coder-1"
UNREACHABLE = "esp32-c6-devkit-coder-4"
ALREADY_COOLING = "esp32-h2-devkit-coder-5"
MANUAL_SENTENCE = ("Press and hold the Boot button, then press the Reset button, "
                   "then release Boot to enter Firmware Download mode")
VENDOR_PAGE = f"""<html><body>
<h1>ESP32-S3-DevKit-Coder-1 User Guide</h1>
<p>This board carries a CP2102N USB-to-UART bridge.</p>
<p>{MANUAL_SENTENCE}. After flashing, press Reset to run the application.</p>
</body></html>"""
GROUNDABLE_MD = f"data/boards/espressif/{GROUNDABLE}/board.md"


def _board(root: Path, board_id: str, soc: str) -> None:
    d = root / "data" / "boards" / "espressif" / board_id
    d.mkdir(parents=True)
    (d / "board.md").write_text(
        f"---\nid: {board_id}\ntype: board\nbrand: espressif\nname: {board_id}\nsoc: {soc}\n"
        f"sources:\n- field: '*'\n  url: https://example.test/{board_id}\n  verified: '2026-01-01'\n"
        f"---\n\n# {board_id}\n")


def _checkout(root: Path) -> Path:
    _board(root, GROUNDABLE, "esp32-s3")
    _board(root, UNREACHABLE, "esp32-c6")
    _board(root, ALREADY_COOLING, "esp32-h2")
    (root / "jr").mkdir()
    # its user guide was tried and failed (`url` set), so it waits out its cooldown; a record with no
    # `url` would be retried once its resolver yields one (jr/stage_backfill.py _is_cooling)
    (root / "jr" / "board_cooldown.json").write_text(json.dumps({"by_board": {ALREADY_COOLING: {
        "board": ALREADY_COOLING, "reason": "doc-unreachable", "field_reasons": {},
        "url": bb.board_user_guide_url(ALREADY_COOLING, "esp32-h2"),
        "timestamp": (NOW - timedelta(days=1)).isoformat(),
        "expires": (NOW + timedelta(days=6)).isoformat()}}}, indent=2, sort_keys=True) + "\n")
    lapsed = {"id": "old-fw", "repo": "o/old-fw", "status": "seen", "reason": "below floor", "pr_ref": None,
              "timestamp": (NOW - timedelta(days=40)).isoformat(), "expires": (NOW - timedelta(days=10)).isoformat()}
    (root / "jr" / "proposed_ledger.json").write_text(
        json.dumps({"by_id": {"old-fw": lapsed}, "by_repo": {"o/old-fw": "old-fw"}}, indent=2, sort_keys=True) + "\n")
    (root / "docs" / "telemetry").mkdir(parents=True)
    (root / "docs" / "telemetry" / "data-trend.jsonl").write_text("")
    (root / "COVERAGE.md").write_text("# coverage\n")
    (root / "untracked-notes.txt").write_text("an untracked file the owner left lying around\n")
    return root


def _fingerprint(root: Path) -> dict:
    """relpath -> sha256 for EVERY file (dotfiles, untracked, bookkeeping), plus every directory."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for d in dirnames:
            out[str(Path(dirpath, d).relative_to(root)) + "/"] = "dir"
        for f in filenames:
            p = Path(dirpath, f)
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


REAL_CLONE = Path(tick.__file__).resolve().parent.parent   # tools.REPO, ledger.DEFAULT_LEDGER_PATH, … point here


def _real_clone_state() -> dict:
    """The developer's own clone, where every module-level REPO constant points: a writer anchored
    on one of those (not on ctx.root) would land here, outside the fake checkout."""
    out = {}
    for rel in ("data", "docs"):
        out.update({f"{rel}/{k}": v for k, v in _fingerprint(REAL_CLONE / rel).items()})
    for p in sorted((REAL_CLONE / "jr").glob("*.json")) + [REAL_CLONE / "COVERAGE.md"]:
        if p.is_file():
            out[str(p.relative_to(REAL_CLONE))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


MUTATING_GH = (("pr", "create"), ("pr", "merge"), ("pr", "close"), ("pr", "edit"), ("pr", "comment"),
               ("issue", "comment"), ("issue", "close"), ("label", "create"))


def _mutating(gh) -> list:
    return [c for c in gh.calls if tuple(c[:2]) in MUTATING_GH or "-X" in c or "--method" in c]


def _vendor_fetch(url):
    """Fake http: the groundable board's user guide answers 200, everything else 404."""
    if url == bb.board_user_guide_url(GROUNDABLE, "esp32-s3"):
        return {"ok": True, "status": 200, "text": VENDOR_PAGE}
    return {"ok": False, "status": 404, "error": "HTTP 404"}


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(bb, "default_fetch", _vendor_fetch)
    monkeypatch.setattr(tools, "fetch_launcher_catalog", lambda *a, **k: [])


def _run(dry_run: bool, git, tmp_path: Path, gh=None, stall_watcher=None):
    return tick.run_tick(dry_run=dry_run, git=git, gh=gh or gh_ok(), now=NOW, env={}, stages=None,
                         gauge=GAUGE, guard=GUARD_OK, notifier=None, snapshot=NO_SNAPSHOT,
                         demand=NO_DEMAND, budget=Budget(clock=lambda: 0.0),
                         lock_path=tmp_path / "lock", stall_watcher=stall_watcher)


def test_dry_run_with_the_real_stages_leaves_the_checkout_byte_identical(tmp_path, monkeypatch, offline, capsys):
    checkout = _checkout(tmp_path / "checkout")
    monkeypatch.setattr(tick, "REPO", checkout)
    before, clone_before = _fingerprint(checkout), _real_clone_state()
    gh = gh_ok()

    r = _run(True, git_ok(tmp_path), tmp_path, gh=gh)

    assert not r.aborted, r.aborted
    assert any(w["path"] == "docs/telemetry/yield.jsonl" for w in r.dry_writes)   # the ledger is a listed would-be write
    assert _fingerprint(checkout) == before          # no byte changed, no file or dir appeared
    assert _real_clone_state() == clone_before       # nor in the clone the module REPO constants point at
    assert _mutating(gh) == []                       # no PR, comment, close or label on GitHub
    assert not [w for w in r.warnings if "ignores dry-run" in w]   # no stage wrote even the throwaway copy
    assert [s["name"] for s in r.stages][0] == "backfill"
    writes = {(w["path"], w["field"]) for w in r.would_write}
    assert (GROUNDABLE_MD, "usb_serial") in writes
    assert (GROUNDABLE_MD, "download_mode") in writes
    assert ("jr/board_cooldown.json", f"by_board.{UNREACHABLE}") in writes
    assert ("jr/board_cooldown.json", f"by_board.{ALREADY_COOLING}") not in writes   # still cooling: not fetched
    assert ("jr/proposed_ledger.json", "by_id.old-fw") in writes       # the lapsed decision a real tick expires
    assert ("docs/telemetry/data-trend.jsonl", "row 2026-09-05") in writes
    assert not r.paths                                # nothing was WRITTEN, only would-be
    line = capsys.readouterr().out
    assert f"{GROUNDABLE_MD}[download_mode,usb_serial," in line
    assert f"jr/board_cooldown.json[by_board.{UNREACHABLE}]" in line


def test_the_scratch_copy_is_removed_after_the_dry_run(tmp_path, monkeypatch, offline):
    checkout = _checkout(tmp_path / "checkout")
    monkeypatch.setattr(tick, "REPO", checkout)
    made = []
    real_copy = tick.dry_run_tree.copy
    monkeypatch.setattr(tick.dry_run_tree, "copy", lambda src: made.append(real_copy(src)) or made[-1])

    r = _run(True, git_ok(tmp_path), tmp_path)

    assert not r.aborted and len(made) == 1
    assert checkout not in made[0].parents and made[0] != checkout
    assert not made[0].exists()


def test_the_same_tick_for_real_writes_the_field_so_the_fixture_is_groundable(tmp_path, monkeypatch, offline):
    checkout = _checkout(tmp_path / "checkout")
    monkeypatch.setattr(tick, "REPO", checkout)
    wt = tmp_path / "wt"
    shutil.copytree(checkout, wt)
    monkeypatch.setattr(publish.tempfile, "mkdtemp", lambda prefix="": str(wt))

    r = _run(False, git_ok(wt, diff=f"M\0{GROUNDABLE_MD}\0"), tmp_path)

    assert not r.aborted, r.aborted
    fm, _ = bb.parse_frontmatter(wt / GROUNDABLE_MD)
    assert fm["usb_serial"] == "cp2102n"
    assert fm["download_mode"] == {"mode": "manual", "steps": MANUAL_SENTENCE}
    cooled = json.loads((wt / "jr" / "board_cooldown.json").read_text())["by_board"]
    assert UNREACHABLE in cooled and ALREADY_COOLING in cooled
    assert GROUNDABLE_MD in r.paths and "jr/board_cooldown.json" in r.paths
    # the yield ledger (SPEC-data-completion.md "Yield"): one row per content stage, riding the tick's commit
    rows = [json.loads(l) for l in (wt / "docs/telemetry/yield.jsonl").read_text().splitlines()]
    assert "docs/telemetry/yield.jsonl" in r.extra_paths and sum(r.split.values()) == 6 and r.split["backfill"] >= 1
    assert {x["stage"]: x["produced"] for x in rows}["backfill"] == 1 and {x["stage"] for x in rows} >= {"backfill", "admit_topics"}
    assert "yield" not in r.allocation          # no earlier rows: nothing to steer by, nothing claimed


def test_a_step_that_ignores_dry_run_writes_only_the_copy_and_is_reported(tmp_path, monkeypatch, offline):
    checkout = _checkout(tmp_path / "checkout")
    monkeypatch.setattr(tick, "REPO", checkout)
    before = _fingerprint(checkout)

    def careless(ctx):
        (ctx.root / "data" / "boards" / "espressif" / GROUNDABLE / "board.md").write_text("clobbered\n")
        (ctx.root / "data" / "stray.json").write_text("{}\n")
        (ctx.root / "COVERAGE.md").unlink()
        return tick.StageResult("careless")

    r = tick.run_tick(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), now=NOW, env={}, stages=[careless],
                      gauge=GAUGE, guard=GUARD_OK, notifier=None, snapshot=NO_SNAPSHOT, demand=NO_DEMAND,
                      budget=Budget(clock=lambda: 0.0))

    assert not r.aborted, r.aborted
    assert _fingerprint(checkout) == before
    writes = {(w["path"], w["field"]) for w in r.would_write}
    assert {(GROUNDABLE_MD, "*"), ("data/stray.json", "*"), ("COVERAGE.md", "(deleted)")} <= writes
    assert sum("ignores dry-run" in w for w in r.warnings) == 3


def test_a_dry_run_that_aborts_mid_stage_still_reports_its_strays_and_drops_the_copy(tmp_path, monkeypatch, offline):
    checkout = _checkout(tmp_path / "checkout")
    monkeypatch.setattr(tick, "REPO", checkout)
    before = _fingerprint(checkout)

    def crashes(ctx):
        (ctx.root / "data" / "half.json").write_text("{")
        raise RuntimeError("boom")

    r = tick.run_tick(dry_run=True, git=git_ok(tmp_path), gh=gh_ok(), now=NOW, env={}, stages=[crashes],
                      gauge=GAUGE, guard=GUARD_OK, notifier=None, snapshot=NO_SNAPSHOT, demand=NO_DEMAND,
                      budget=Budget(clock=lambda: 0.0))

    assert r.aborted == "RuntimeError: boom"
    assert _fingerprint(checkout) == before
    assert ("data/half.json", "*") in {(w["path"], w["field"]) for w in r.would_write}


def test_the_stall_watch_runs_only_once_the_ledger_holds_rows_and_gets_the_ticks_evidence(tmp_path, monkeypatch, offline):
    """SPEC-jr-self-heal.md §1b: the first tick has no yield rows, so no stall watch; with a full silent window
    the watcher gets the stall, the yields, this tick's stage summaries and rejects."""
    import yield_ledger as yl
    from datetime import timedelta
    calls = []
    def watcher(stall, yields, stages, rejects, now, dry_run):
        calls.append({"stall": stall, "yields": yields, "stages": [s["name"] for s in stages], "dry_run": dry_run})
        return {"status": "ok", "incidents": ["deadbeef0000"] if stall else [], "resolved": [], "nudges": []}
    checkout = _checkout(tmp_path / "checkout")
    monkeypatch.setattr(tick, "REPO", checkout)
    wt = tmp_path / "wt"
    shutil.copytree(checkout, wt)
    monkeypatch.setattr(publish.tempfile, "mkdtemp", lambda prefix="": str(wt))
    r = _run(False, git_ok(wt, diff=f"M\0{GROUNDABLE_MD}\0"), tmp_path, stall_watcher=watcher)
    assert not r.aborted and calls == [] and r.stall_watch == {}          # no rows before this tick: nothing to judge
    # a second checkout whose ledger says every lane was silent for 48 ticks (topics' own stall window)
    checkout2 = _checkout(tmp_path / "checkout2")
    rows = []
    for h in range(48, 0, -1):
        rows += yl.rows_for_tick([{"name": n, "produced": 0, "paths": [], "counts": {}} for n in ("backfill", "admit", "boardmap", "admit_topics")],
                                 {"backfill": 3, "firmware": 3}, NOW - timedelta(hours=h), units_topics=2)
    yl.append_rows(checkout2 / "docs/telemetry/yield.jsonl", rows)
    monkeypatch.setattr(tick, "REPO", checkout2)
    wt2 = tmp_path / "wt2"
    shutil.copytree(checkout2, wt2)
    monkeypatch.setattr(publish.tempfile, "mkdtemp", lambda prefix="": str(wt2))
    r = _run(False, git_ok(wt2, diff=f"M\0{GROUNDABLE_MD}\0"), tmp_path, stall_watcher=watcher)
    assert not r.aborted, r.aborted
    assert len(calls) == 1 and set(calls[0]["stall"]["lanes"]) >= {"firmware", "topics"} and calls[0]["dry_run"] is False
    assert calls[0]["yields"]["ticks_in_window"] == 24 and "backfill" in calls[0]["stages"]
    assert calls[0]["stall"]["stall_ticks"]["topics"] == 48 and calls[0]["stall"]["stall_ticks"]["firmware"] == 24
    assert r.stall_watch["incidents"] == ["deadbeef0000"]
    assert any("stall incident deadbeef0000" in w for w in r.warnings) and any(w.startswith("stall:") for w in r.warnings)


def test_a_lane_that_produces_in_the_judging_tick_opens_no_stall_incident(tmp_path, monkeypatch, offline):
    """SPEC-jr-self-heal.md §1b (2026-12-11): the stall window ends with the tick that judges it. Every lane was
    silent for 48 ticks and this tick's backfill fills the groundable board: backfill leaves the stall the watcher
    gets (and counts as producing, so an open incident resolves now); the silent lanes stay stalled. Incident
    214785f8dec6-4 was opened, and the heal delegate dispatched, by exactly such a tick."""
    import yield_ledger as yl
    from datetime import timedelta
    calls = []
    def watcher(stall, yields, stages, rejects, now, dry_run):
        calls.append({"stall": stall, "yields": yields})
        return {"status": "ok", "incidents": [], "resolved": [], "nudges": []}
    checkout = _checkout(tmp_path / "checkout")
    rows = []
    for h in range(48, 0, -1):
        rows += yl.rows_for_tick([{"name": n, "produced": 0, "paths": [], "counts": {}} for n in ("backfill", "admit", "boardmap", "admit_topics")],
                                 {"backfill": 3, "firmware": 3}, NOW - timedelta(hours=h), units_topics=2)
    yl.append_rows(checkout / "docs/telemetry/yield.jsonl", rows)
    monkeypatch.setattr(tick, "REPO", checkout)
    wt = tmp_path / "wt"
    shutil.copytree(checkout, wt)
    monkeypatch.setattr(publish.tempfile, "mkdtemp", lambda prefix="": str(wt))
    r = _run(False, git_ok(wt, diff=f"M\0{GROUNDABLE_MD}\0"), tmp_path, stall_watcher=watcher)
    assert not r.aborted, r.aborted
    backfill = next(s for s in r.stages if s["name"] == "backfill")
    assert int(backfill.get("produced") or 0) >= 1                 # this tick's own backfill filled a board
    assert len(calls) == 1 and "backfill" not in calls[0]["stall"]["lanes"]
    assert {"firmware", "topics"} <= set(calls[0]["stall"]["lanes"])
    assert calls[0]["yields"]["backfill"]["produced"] >= 1
    assert not any(w.startswith("stall:") and "backfill" in w for w in r.warnings)
    assert any(w.startswith("stall:") and "firmware produced nothing" in w for w in r.warnings)
