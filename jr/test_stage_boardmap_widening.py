"""jr/stage_boardmap.py — a `socs` widening is written only when the receipt guard's own chip_widening accepts it
(plan 2026-12-31-jr-e3-widening). A widening cited by a release page, a manifest JSON
or a workflow file can never pass E3, so the record is not edited and the signal stays in signals.json; a mixed
widening writes the provable chips only; an unreadable upstream widens nothing this tick. Tmp trees, fake upstream."""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import board_alias
import stage_boardmap as sb
import tick
from budget import Budget, BudgetExceeded

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import receipt_guard as rg  # noqa: E402

SHA = "c" * 40
TODAY = "2026-12-31"
NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
FMD = "data/firmware/seed/firmware.md"
FW = """\
---
id: seed
type: firmware
name: Seed
url: https://github.com/o/seed
category: multi
socs:
- esp32
sources:
- field: '*'
  url: https://github.com/o/seed
  verified: '2026-12-01'
---

Body.
"""
PIO = "[platformio]\ndefault_envs = nanoc6\n\n[env:nanoc6]\nplatform = espressif32\nboard = m5stack-nanoc6\n"
PIO_LINE = "https://github.com/o/seed/blob/main/platformio.ini#L6"
WORKFLOW = "jobs:\n  build:\n    strategy:\n      matrix:\n        board: [m5stack-nanoc6]\n"
DESCRIPTION = "Seed firmware for the M5Stack NanoC6 and the M5Stack Cardputer"
RELEASE_PAGE = "https://github.com/o/seed/releases/tag/v1"
MANIFEST_URL = "https://github.com/o/seed/releases/download/v1/manifest.json"


def upstream(pio=None, asset=None, manifest=None, workflow=None):
    """(api, raw, raw_bytes) of a fake o/seed: derive's reads at `main`, the guard's at the commit `main` names."""
    files = {}
    if pio is not None:
        files["platformio.ini"] = pio
    if workflow is not None:
        files[".github/workflows/build.yml"] = workflow
    tree = {"truncated": False, "tree": [{"path": p, "type": "blob", "mode": "100644", "sha": "b" * 40}
                                         for p in [*files, "README.md"]]}
    assets = ([{"name": asset, "browser_download_url": f"https://github.com/o/seed/releases/download/v1/{asset}"}]
              if asset else [])
    if manifest is not None:
        assets.append({"name": "manifest.json", "size": 200, "browser_download_url": MANIFEST_URL})

    def api(path):
        if path == "repos/o/seed":
            return {"default_branch": "main", "id": 7, "full_name": "o/seed", "description": DESCRIPTION}
        if path == "repos/o/seed/readme":
            return {"content": base64.b64encode(DESCRIPTION.encode()).decode()}
        if path == "repos/o/seed/commits/main":
            return {"sha": SHA}
        if path.startswith(("repos/o/seed/git/trees/main", f"repos/o/seed/git/trees/{SHA}")):
            return tree
        if path.startswith("repos/o/seed/releases"):
            rel = {"tag_name": "v1", "assets": assets}
            return rel if path.endswith("/latest") else [rel]
        raise RuntimeError("404 " + path)

    def raw(url):
        if url == MANIFEST_URL and manifest is not None:
            return json.dumps(manifest)
        for ref in ("main", SHA):
            prefix = f"https://raw.githubusercontent.com/o/seed/{ref}/"
            if url.startswith(prefix):
                return files.get(url[len(prefix):])
        return None

    def raw_bytes(url):
        text = raw(url)
        return None if text is None else text.encode("utf-8")
    return api, raw, raw_bytes


@pytest.fixture
def root(tmp_path):
    shutil.copytree(REPO / "data" / "boards", tmp_path / "data" / "boards")
    shutil.copytree(REPO / "data" / "modules", tmp_path / "data" / "modules")
    (tmp_path / "data" / "firmware" / "seed").mkdir(parents=True)
    (tmp_path / FMD).write_text(FW)
    (tmp_path / "data" / "recipes").mkdir()
    return tmp_path


def _platformio_verdict(environ, have_platformio: bool) -> str | None:
    """Without PlatformIO: "skip" on a host with no `CI` variable at all, "fail" under CI (`CI=` is CI, like
    scripts/test_receipt_guard.py), so the success path against the real gate can never pass CI as a skip."""
    if have_platformio:
        return None
    return "fail" if "CI" in environ else "skip"


@pytest.fixture
def platformio():
    """The guard reads a cited line with the pinned PlatformIO (jr/requirements-claims.txt): CI installs it and runs
    every case (a missing install fails there); a host without it and no `CI` skips the cases that need a verdict."""
    verdict = _platformio_verdict(os.environ, importlib.util.find_spec("platformio") is not None)
    why = "PlatformIO 6.2.0 (jr/requirements-claims.txt) is not installed on this host"
    if verdict == "fail":
        pytest.fail(f"{why}, and CI must install it: the widening success path would go unexercised")
    if verdict == "skip":
        pytest.skip(f"{why}; CI installs it")


def map_seed(root, up, dry_run=False):
    api, raw, raw_bytes = up
    return sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=raw_bytes, today=TODAY, dry_run=dry_run)


def _git(repo, *args):
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, (args, p.stderr)


def gate_accepts(root, tmp_path, up):
    """The receipt guard's own E3 exception, run on (the record before, the record Jr wrote): its receipt lines."""
    repo = tmp_path / "gate"
    (repo / "data/firmware/seed").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    for text in (FW, (root / FMD).read_text()):
        (repo / FMD).write_text(text)
        _git(repo, "add", "-A")
        _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    api, _, raw_bytes = up
    lines, why = rg.chip_widening(repo, "HEAD~1", "HEAD", FMD, catalog=board_alias.atlas_boards(root), files={},
                                  api=api, raw_bytes=raw_bytes)
    assert lines, why
    return lines


def _socs_rows(root):
    import yaml
    fm = yaml.safe_load((root / FMD).read_text().split("---\n")[1])
    return fm["socs"], [s["url"] for s in fm["sources"] if s["field"] == "socs"]


def _unedited(root, r):
    assert (root / FMD).read_text() == FW
    assert r["socs_added"] == [] and FMD not in r["paths"]
    assert any(n.startswith("socs not widened") for n in r["notes"]), r["notes"]


def test_a_release_asset_only_widening_does_not_edit_the_firmware_record(root):
    r = map_seed(root, upstream(asset="seed_m5stack-cardputer.bin"))
    assert "m5cardputer__seed" in r["written"]                          # the recipe is still written
    _unedited(root, r)
    sig = json.loads((root / "data/firmware/seed/signals.json").read_text())
    assert "m5cardputer" in sig["resolved"]["boards"]                    # the signal stays in the bookkeeping
    assert any(s["kind"] == "asset" for s in sig["signals"])


@pytest.mark.parametrize("up", [
    {"manifest": {"name": "M5Stack Cardputer", "builds": [{"chipFamily": "ESP32-S3", "parts": []}]}},
    {"workflow": WORKFLOW},
], ids=["manifest-only", "workflow-only"])
def test_a_manifest_or_workflow_only_widening_does_not_edit_the_firmware_record(root, up):
    r = map_seed(root, upstream(**up))
    assert r["signals"] >= 1 and (r["written"] or r["existing"])
    _unedited(root, r)
    assert (root / "data/firmware/seed/signals.json").exists()


def test_a_platformio_line_widening_is_written_and_the_gate_accepts_it(root, tmp_path, platformio):
    up = upstream(pio=PIO)
    r = map_seed(root, up)
    assert r["socs_added"] == ["esp32-c6"] and FMD in r["paths"]
    assert _socs_rows(root) == (["esp32", "esp32-c6"], [PIO_LINE])
    assert any("esp32-c6 verified live" in ln for ln in gate_accepts(root, tmp_path, up))


def test_a_mixed_widening_writes_only_the_provable_chip_and_the_gate_accepts_it(root, tmp_path, platformio):
    up = upstream(pio=PIO, asset="seed_m5stack-cardputer.bin")         # c6: a build-file line; s3: a release asset
    r = map_seed(root, up)
    assert {"m5nanoc6__seed", "m5cardputer__seed"} <= set(r["written"])
    assert r["socs_added"] == ["esp32-c6"]
    assert _socs_rows(root) == (["esp32", "esp32-c6"], [PIO_LINE])
    assert any(n.startswith("socs not widened") and "esp32-s3" in n for n in r["notes"]), r["notes"]
    gate_accepts(root, tmp_path, up)


def test_a_dry_run_reports_the_same_widening_the_write_makes(root, platformio):
    r = map_seed(root, upstream(pio=PIO, asset="seed_m5stack-cardputer.bin"), dry_run=True)
    socs = [w for w in r["would_write_paths"] if w["field"] == "socs"]
    assert socs == [{"path": FMD, "field": "socs", "value": ["esp32-c6"]}]
    assert (root / FMD).read_text() == FW


def _retried(root, r, why):
    """No widening, and the fresh signals.json carries the retry mark: the selector's FRESH_DAYS skip must not hide
    the firmware, and the signals that did read stay in the bookkeeping."""
    _unedited(root, r)
    assert any(why in n and "retried next tick" in n for n in r["notes"]), r["notes"]
    assert "signals marked for retry: the socs widening is retried next tick" in r["notes"]
    sig = json.loads((root / "data/firmware/seed/signals.json").read_text())
    assert sig[sb.WIDENING_RETRY] == {"day": TODAY, "chips": ["esp32-c6"]} and "m5nanoc6__seed" in r["written"]
    assert sb.select_firmware(root, 1, datetime(2027, 1, 1, tzinfo=timezone.utc)) == ["seed"]


def test_an_unreadable_cited_file_widens_nothing_this_tick(root, platformio):
    api, raw, _ = upstream(pio=PIO)
    reads = []

    def down(url):
        reads.append(url)
        raise rg.Unreadable(f"{url}: HTTP 503")
    _retried(root, sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=down, today=TODAY), "upstream unreadable")
    assert reads                                                         # the guard reached the cited file


def test_a_host_without_platformio_widens_nothing_this_tick(root, monkeypatch):
    monkeypatch.setattr(rg, "importlib", SimpleNamespace(util=SimpleNamespace(find_spec=lambda name: None)))
    _retried(root, map_seed(root, upstream(pio=PIO)), "PlatformIO is not installed")


def test_a_budget_that_runs_out_mid_check_widens_nothing_this_tick(root, platformio):
    api, raw, _ = upstream(pio=PIO)

    def spent(url):
        raise BudgetExceeded("call budget exhausted (raw)")
    _retried(root, sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=spent, today=TODAY), "tick budget ran out")


def test_the_stage_charges_every_read_of_the_widening_check(root, platformio):
    api, raw, raw_bytes = upstream(pio=PIO)
    n = {"api": 0, "raw": 0, "bytes": 0}

    def counted(key, fn):
        def call(*a):
            n[key] += 1
            return fn(*a)
        return call
    b = Budget(clock=lambda: 0.0)
    gh = b.wrap(lambda *a: SimpleNamespace(returncode=0, stdout=json.dumps(counted("api", api)(a[1]))))
    ctx = tick.TickContext(root=root, ledger_path=root / "jr" / "proposed_ledger.json", now=NOW, gh=gh,
                           git=lambda *a: None, budget=b, dry_run=False, env={})
    res = sb.run(ctx, budget=1, raw=counted("raw", raw), raw_bytes=counted("bytes", raw_bytes), only=["seed"])
    assert "socs +esp32-c6" in res.summary and FMD in res.paths
    assert n["bytes"] >= 1 and b.calls == n["api"] + n["raw"] + n["bytes"]


def test_a_symlinked_upstream_tree_widens_nothing(root, platformio):
    api, raw, raw_bytes = upstream(pio=PIO)

    def linked(path):
        doc = api(path)
        if f"/git/trees/{SHA}" in path:
            doc = {**doc, "tree": [*doc["tree"], {"path": "lib", "type": "blob", "mode": "120000", "sha": "d" * 40}]}
        return doc
    r = sb.map_one("seed", root=root, api=linked, raw=raw, raw_bytes=raw_bytes, today=TODAY)
    _unedited(root, r)
    assert any("symlink in the tree" in n for n in r["notes"]), r["notes"]


@pytest.mark.parametrize("dry_run", [False, True], ids=["write", "dry-run"])
def test_a_record_merge_socs_refuses_is_reported_and_left_untouched(root, dry_run):
    odd = FW.replace("socs:\n- esp32\n", "socs: esp32\n")             # not a list: merge_socs will not touch it
    (root / FMD).write_text(odd)
    r = map_seed(root, upstream(pio=PIO), dry_run=dry_run)
    assert (root / FMD).read_text() == odd and r["socs_added"] == []
    assert any(n.startswith("socs not widened: ") and "socs is not a list" in n for n in r["notes"]), r["notes"]


def test_a_malformed_upstream_answer_in_the_check_is_retried_not_refused(root, platformio):
    api, raw, raw_bytes = upstream(pio=PIO)

    def garbled(path):
        if f"/git/trees/{SHA}" in path:                                  # the guard's read, not derive's
            raise json.JSONDecodeError("Expecting value", "", 0)          # a ValueError, unlike merge_socs' refusal
        return api(path)
    _retried(root, sb.map_one("seed", root=root, api=garbled, raw=raw, raw_bytes=raw_bytes, today=TODAY),
             "upstream unreadable")


def test_one_chip_with_many_unprovable_pages_does_not_starve_another_chip(root, platformio):
    import widening_proof
    api, _, raw_bytes = upstream(pio=PIO)
    pages = [f"https://github.com/o/seed/releases/tag/v{i}" for i in range(12)]
    proof = widening_proof.provable(root / FMD, {"esp32-c3": pages, "esp32-c6": [PIO_LINE]}, TODAY,
                                    catalog=board_alias.atlas_boards(root), api=api, raw_bytes=raw_bytes)
    assert (proof.chips, proof.urls, proof.unreadable) == (["esp32-c6"], [PIO_LINE], False)
    assert any("esp32-c3" in n for n in proof.notes), proof.notes


def test_a_valid_line_after_many_rejected_pages_still_proves_its_chip(root, platformio):
    import widening_proof
    api, _, raw_bytes = upstream(pio=PIO)
    pages = [f"https://github.com/o/seed/releases/tag/v{i}" for i in range(12)] + [PIO_LINE]   # the 13th page
    proof = widening_proof.provable(root / FMD, {"esp32-c6": pages}, TODAY, catalog=board_alias.atlas_boards(root),
                                    api=api, raw_bytes=raw_bytes)
    assert (proof.chips, proof.urls, proof.notes, proof.unreadable) == (["esp32-c6"], [PIO_LINE], [], False)


def test_one_proven_chip_is_judged_once_and_each_upstream_file_read_once(root, platformio, monkeypatch):
    import widening_proof
    api, _, raw_bytes = upstream(pio=PIO)
    runs, reads = [], []
    judge = rg.chip_widening
    monkeypatch.setattr(rg, "chip_widening", lambda *a, **k: runs.append(a) or judge(*a, **k))

    def counted(url):
        reads.append(url)
        return raw_bytes(url)
    not_a_board_line = PIO_LINE.replace("#L6", "#L5")                 # `platform = ...`: the gate reads it, refuses
    proof = widening_proof.provable(root / FMD, {"esp32-c3": [RELEASE_PAGE], "esp32-c6": [not_a_board_line, PIO_LINE]},
                                    TODAY, catalog=board_alias.atlas_boards(root), api=api, raw_bytes=counted)
    assert (proof.chips, proof.urls) == (["esp32-c6"], [PIO_LINE])
    assert len(runs) == 3                                                # c3's page, c6's two pages: no fourth recheck
    assert reads == [f"https://raw.githubusercontent.com/o/seed/{SHA}/platformio.ini"]   # two PlatformIO runs, one read


def test_the_callers_git_environment_never_reaches_the_scratch_repo(root, tmp_path, platformio, monkeypatch):
    """GIT_DIR / GIT_WORK_TREE / GIT_INDEX_FILE exported by the caller (a hook, a worktree script) must not point the
    throwaway repo's `add -A` / `commit` at the caller's checkout: its HEAD, index and files stay as they were."""
    import widening_proof
    caller = tmp_path / "caller"
    caller.mkdir()
    _git(caller, "init", "-q")
    (caller / "tracked.txt").write_text("v1\n")
    _git(caller, "add", "-A")
    _git(caller, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    (caller / "tracked.txt").write_text("dirty, unstaged\n")
    (caller / "untracked.txt").write_text("not mine to stage\n")

    def state():
        return [subprocess.run(["git", *a], cwd=caller, capture_output=True, text=True).stdout
                for a in (["rev-parse", "HEAD"], ["ls-files", "-s"], ["status", "--porcelain"],
                          ["log", "--all", "--oneline"])]
    before = state()
    monkeypatch.setenv("GIT_DIR", str(caller / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(caller))
    monkeypatch.setenv("GIT_INDEX_FILE", str(caller / ".git" / "index"))
    api, _, raw_bytes = upstream(pio=PIO)
    proof = widening_proof.provable(root / FMD, {"esp32-c6": [PIO_LINE]}, TODAY,
                                    catalog=board_alias.atlas_boards(root), api=api, raw_bytes=raw_bytes)
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_WORK_TREE")
    monkeypatch.delenv("GIT_INDEX_FILE")
    assert state() == before
    assert (proof.chips, proof.urls, proof.unreadable) == (["esp32-c6"], [PIO_LINE], False), proof.notes


def test_the_guard_keeps_the_callers_path_and_auth_while_the_scratch_env_holds(root, tmp_path, platformio,
                                                                              monkeypatch):
    """Only the git repo-selection variables are dropped for the guard: git found only through the caller's PATH,
    and the caller's token, still reach the guard's run, so a valid PlatformIO line still widens."""
    import widening_proof
    bindir, nowhere = tmp_path / "bin", tmp_path / "nowhere"
    bindir.mkdir()
    nowhere.mkdir()
    (bindir / "git").symlink_to(shutil.which("git"))
    monkeypatch.setattr(os, "defpath", str(nowhere))                  # git is not on the default search path
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.setenv("GITHUB_TOKEN", "caller-token")
    api, _, raw_bytes = upstream(pio=PIO)
    tokens = []

    def authed(path):
        tokens.append(os.environ.get("GITHUB_TOKEN"))
        return api(path)
    proof = widening_proof.provable(root / FMD, {"esp32-c6": [PIO_LINE]}, TODAY,
                                    catalog=board_alias.atlas_boards(root), api=authed, raw_bytes=raw_bytes)
    assert (proof.chips, proof.urls, proof.unreadable) == (["esp32-c6"], [PIO_LINE], False), proof.notes
    assert tokens and set(tokens) == {"caller-token"}


@pytest.mark.parametrize("spare", [0, 1], ids=["cap-spent-before-the-check", "cap-spent-mid-check"])
def test_the_widening_check_is_held_to_the_firmwares_call_cap(root, platformio, monkeypatch, spare):
    """map_one's max_calls caps every read made for one firmware, the widening check's included: with the cap spent
    (before the check, or after its first read) the check makes no further read and the record is not edited. The
    same repo spends the same cap next tick, so the firmware is retried at its next FRESH_DAYS turn, not every tick."""
    import widening_proof
    api, raw, raw_bytes = upstream(pio=PIO)
    reads, at_check = [], []

    def counted(fn):
        def call(x):
            reads.append(x)
            return fn(x)
        return call
    prove = widening_proof.provable
    monkeypatch.setattr(widening_proof, "provable", lambda *a, **k: at_check.append(len(reads)) or prove(*a, **k))
    sb.map_one("seed", root=root, api=counted(api), raw=counted(raw), raw_bytes=counted(raw_bytes), today=TODAY,
               dry_run=True)
    before = at_check[0]
    assert len(reads) > before                                            # uncapped, the check does read upstream
    (root / "data/firmware/seed/signals.json").unlink(missing_ok=True)
    reads.clear()
    r = sb.map_one("seed", root=root, api=counted(api), raw=counted(raw), raw_bytes=counted(raw_bytes), today=TODAY,
                   max_calls=before + spare)
    assert len(reads) == before + spare, reads
    _unedited(root, r)
    assert any("call cap" in n and "next FRESH_DAYS turn" in n for n in r["notes"]), r["notes"]
    sig = json.loads((root / "data/firmware/seed/signals.json").read_text())
    assert sb.WIDENING_RETRY not in sig
    assert sb.select_firmware(root, 1, datetime(2027, 1, 1, tzinfo=timezone.utc)) == []
    assert sb.select_firmware(root, 1, datetime(2027, 1, 7, 12, tzinfo=timezone.utc)) == ["seed"]


def test_a_derivation_that_spends_its_whole_share_still_leaves_the_widening_check_its_reads(root, platformio,
                                                                                          monkeypatch):
    """A big repo spends every call of derive's share (meshtastic, bruce, ... note "call budget exhausted at 30"):
    the firmware's cap still holds the README and the widening check on top of it."""
    real = sb.derive.derive

    def greedy(owner_repo, *, api, raw, max_calls, today):
        d = real(owner_repo, api=api, raw=raw, max_calls=max_calls, today=today)
        for _ in range(max_calls - d["calls"]):
            api("repos/o/seed")
        return {**d, "calls": max_calls}
    monkeypatch.setattr(sb.derive, "derive", greedy)
    r = map_seed(root, upstream(pio=PIO))
    assert r["calls"] == sb.DERIVE_CALLS < sb.CALLS_PER_FIRMWARE
    assert r["socs_added"] == ["esp32-c6"], r["notes"]


def test_a_retried_widening_on_fresh_signals_is_selected_again_despite_fresh_days(root, platformio):
    """Signals fetched today and every board already a recipe: FRESH_DAYS would hide the firmware. A forced run
    (--firmware) whose widening check cannot read the cited file records the retry, the next automatic selection
    picks the firmware anyway, and the widening that then succeeds clears the retry."""
    api, raw, raw_bytes = upstream(pio=PIO)
    (root / FMD).write_text(FW.replace("- esp32\n", "- esp32\n- esp32-c6\n", 1))   # nothing to widen: signals written
    sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=raw_bytes, today=TODAY)
    (root / FMD).write_text(FW)
    sig = root / "data/firmware/seed/signals.json"
    assert sig.exists() and (root / "data/recipes/m5nanoc6__seed/recipe.md").exists()
    assert sb.select_firmware(root, 1, NOW) == []                       # fresh, nothing missing: skipped

    def down(url):
        raise rg.Unreadable(f"{url}: HTTP 503")
    dry = sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=down, today=TODAY, dry_run=True)
    assert {"path": "data/firmware/seed/signals.json", "field": "*", "value": None} in dry["would_write_paths"]
    b = Budget(clock=lambda: 0.0)
    gh = b.wrap(lambda *a: SimpleNamespace(returncode=0, stdout=json.dumps(api(a[1]))))
    ctx = tick.TickContext(root=root, ledger_path=root / "jr" / "proposed_ledger.json", now=NOW, gh=gh,
                           git=lambda *a: None, budget=b, dry_run=False, env={})
    res = sb.run(ctx, budget=1, raw=raw, raw_bytes=down, only=["seed"])
    assert "upstream unreadable" in res.summary and (root / FMD).read_text() == FW
    assert sb.select_firmware(root, 1, NOW) == ["seed"]                  # the retry outranks FRESH_DAYS

    r = sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=raw_bytes, today=TODAY)
    assert r["socs_added"] == ["esp32-c6"]
    assert sb.select_firmware(root, 1, NOW) == []                       # widened: the retry is cleared


@pytest.mark.parametrize("environ, have, verdict", [({}, False, "skip"), ({"CI": ""}, False, "fail"),
                                                    ({"CI": "true"}, False, "fail"), ({}, True, None),
                                                    ({"CI": "true"}, True, None)])
def test_without_platformio_only_a_host_with_no_ci_variable_skips_and_ci_fails(environ, have, verdict):
    assert _platformio_verdict(environ, have) == verdict


def test_a_degraded_read_that_keeps_the_old_signals_drops_a_stale_retry_mark(root, platformio):
    """The widening a retry mark waited for succeeds, but some endpoint fails and fewer boards resolve, so the old
    signals.json is kept: kept without the mark, or the firmware would skip FRESH_DAYS every tick for nothing."""
    api, raw, raw_bytes = upstream(pio=PIO)
    sig = root / "data/firmware/seed/signals.json"
    sig.write_text(json.dumps({"fetched": TODAY, "errors": 0, "signals": [{"kind": "pio", "token": "x", "rank": 1}],
                               "resolved": {"boards": ["m5cardputer", "m5nanoc6"]},
                               sb.WIDENING_RETRY: {"day": TODAY, "chips": ["esp32-c6"]}}))

    def degraded(path):
        if path.startswith("repos/o/seed/releases"):
            raise RuntimeError("HTTP 503")
        return api(path)
    r = sb.map_one("seed", root=root, api=degraded, raw=raw, raw_bytes=raw_bytes, today=TODAY)
    assert r["socs_added"] == ["esp32-c6"] and any(n.startswith("degraded read") for n in r["notes"]), r["notes"]
    kept = json.loads(sig.read_text())
    assert kept["resolved"]["boards"] == ["m5cardputer", "m5nanoc6"] and sb.WIDENING_RETRY not in kept
    assert sb.select_firmware(root, 1, NOW) == []


def test_a_degraded_read_that_never_rechecks_the_pending_chip_keeps_its_retry_mark(root, platformio):
    """S3 already listed, C6 waiting for its widening check: a degraded read whose build-file fetch fails never sees
    C6 again (only the S3 release signal reads), so the mark C6 waits on survives and the selector still picks it."""
    api, raw, raw_bytes = upstream(pio=PIO, asset="seed_m5stack-cardputer.bin")
    with_s3 = FW.replace("- esp32\n", "- esp32\n- esp32-s3\n", 1)
    (root / FMD).write_text(with_s3.replace("- esp32-s3\n", "- esp32-s3\n- esp32-c6\n", 1))   # signals written
    sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=raw_bytes, today=TODAY)
    (root / FMD).write_text(with_s3)

    def down(url):
        raise rg.Unreadable(f"{url}: HTTP 503")
    sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=down, today=TODAY)
    sig = root / "data/firmware/seed/signals.json"
    marked = json.loads(sig.read_text())
    assert marked.get(sb.WIDENING_RETRY) and sb.select_firmware(root, 1, NOW) == ["seed"]

    def no_build_file(url):
        if url.endswith("platformio.ini"):
            raise RuntimeError("HTTP 503")
        return raw(url)
    r = sb.map_one("seed", root=root, api=api, raw=no_build_file, raw_bytes=raw_bytes, today=TODAY)
    assert r["socs_added"] == [] and any(n.startswith("degraded read") for n in r["notes"]), r["notes"]
    assert (root / FMD).read_text() == with_s3
    assert json.loads(sig.read_text()) == marked                         # the pending C6 was never re-checked
    assert sb.select_firmware(root, 1, NOW) == ["seed"]


def test_a_derivation_that_spends_the_whole_cap_leaves_no_call_for_the_readme(root, platformio, monkeypatch):
    """max_calls 30, all of it spent by derive: the README read goes through the same cap, so it is not made (no 31st
    call), and with the cap spent nothing is widened this tick."""
    real = sb.derive.derive

    def greedy(owner_repo, *, api, raw, max_calls, today):
        d = real(owner_repo, api=api, raw=raw, max_calls=max_calls, today=today)
        for _ in range(max_calls - d["calls"]):
            api("repos/o/seed")
        return {**d, "calls": max_calls}
    monkeypatch.setattr(sb.derive, "derive", greedy)
    api, raw, raw_bytes = upstream(pio=PIO)
    reads = []

    def counted(fn):
        def call(x):
            reads.append(x)
            return fn(x)
        return call
    r = sb.map_one("seed", root=root, api=counted(api), raw=counted(raw), raw_bytes=counted(raw_bytes), today=TODAY,
                   max_calls=30)
    assert len(reads) == 30 and "repos/o/seed/readme" not in reads, reads[30:]
    _unedited(root, r)
    assert any("call cap" in n for n in r["notes"]), r["notes"]


def test_a_first_mapping_whose_widening_is_unreadable_persists_its_signals_with_the_retry_mark(root):
    """No signals.json yet: derive reads a Cardputer release asset and a NanoC6 build-file line, the recipes are
    written, and the guard's byte read answers HTTP 503. The signals that did read are persisted for the offline
    audit, carrying the retry mark, so the selector still picks the firmware on the next tick despite FRESH_DAYS."""
    api, raw, _ = upstream(pio=PIO, asset="seed_m5stack-cardputer.bin")

    def down(url):
        raise rg.Unreadable(f"{url}: HTTP 503")
    r = sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=down, today=TODAY)
    assert {"m5nanoc6__seed", "m5cardputer__seed"} <= set(r["written"])
    _unedited(root, r)
    sig = json.loads((root / "data/firmware/seed/signals.json").read_text())
    assert any(s["kind"] == "asset" for s in sig["signals"])              # the Cardputer release signal is kept
    assert sig["resolved"]["boards"] == ["m5cardputer", "m5nanoc6"]
    assert sig[sb.WIDENING_RETRY] == {"day": TODAY, "chips": ["esp32-c6", "esp32-s3"]}
    assert sb.select_firmware(root, 1, NOW) == ["seed"]


def test_a_degraded_read_with_the_same_boards_keeps_the_mark_of_a_chip_it_never_rechecked(root):
    """Saved signals list only the Cardputer, with C6 waiting for its widening check. On the retry the build-file
    fetch fails while the Cardputer release still reads: the board set is unchanged, so fresh signals are written,
    but C6 received no verdict, so its mark survives on them and the selector still picks the firmware."""
    with_s3 = FW.replace("- esp32\n", "- esp32\n- esp32-s3\n", 1)
    (root / FMD).write_text(with_s3)
    first = upstream(asset="seed_m5stack-cardputer.bin")                # the Cardputer alone: nothing to widen
    sb.map_one("seed", root=root, api=first[0], raw=first[1], raw_bytes=first[2], today="2026-12-20")
    sig = root / "data/firmware/seed/signals.json"
    saved = json.loads(sig.read_text())
    assert saved["resolved"]["boards"] == ["m5cardputer"]
    sig.write_text(json.dumps({**saved, sb.WIDENING_RETRY: {"day": "2026-12-20", "chips": ["esp32-c6"]}}))
    api, raw, raw_bytes = upstream(pio=PIO, asset="seed_m5stack-cardputer.bin")   # later, the NanoC6 appears

    def no_build_file(url):
        if url.endswith("platformio.ini"):
            raise RuntimeError("HTTP 503")
        return raw(url)
    r = sb.map_one("seed", root=root, api=api, raw=no_build_file, raw_bytes=raw_bytes, today=TODAY)
    assert r["errors"] and r["socs_added"] == [] and (root / FMD).read_text() == with_s3
    doc = json.loads(sig.read_text())
    assert doc["fetched"] == TODAY and doc["resolved"]["boards"] == ["m5cardputer"]
    assert doc[sb.WIDENING_RETRY] == {"day": "2026-12-20", "chips": ["esp32-c6"]}
    assert sb.select_firmware(root, 1, NOW) == ["seed"]


def test_a_complete_read_that_no_longer_names_a_pending_chip_drops_its_mark(root):
    """The same saved state, read in full: no endpoint fails and upstream no longer names the NanoC6, so nothing is
    left to retry and the firmware waits for its FRESH_DAYS turn."""
    with_s3 = FW.replace("- esp32\n", "- esp32\n- esp32-s3\n", 1)
    (root / FMD).write_text(with_s3)
    api, raw, raw_bytes = upstream(asset="seed_m5stack-cardputer.bin")
    sig = root / "data/firmware/seed/signals.json"
    sig.write_text(json.dumps({"fetched": "2026-12-20", "errors": 0, "signals": [],
                               "resolved": {"boards": ["m5cardputer"]},
                               sb.WIDENING_RETRY: {"day": "2026-12-20", "chips": ["esp32-c6"]}}))
    r = sb.map_one("seed", root=root, api=api, raw=raw, raw_bytes=raw_bytes, today=TODAY)
    assert r["errors"] == 0
    assert sb.WIDENING_RETRY not in json.loads(sig.read_text())
    assert sb.select_firmware(root, 1, NOW) == []


def test_the_candidate_loop_stops_at_the_ticks_time_between_guard_evaluations(root, monkeypatch):
    """Guard evaluations after the first read cached upstream files, so no budget wrapper sees them: the tick's
    clock is checked before each one. The first evaluation spends the tick's time, the second is never made, and
    nothing is widened this tick."""
    import widening_proof
    runs = []

    def judge(*a, **k):
        runs.append(a)
        return None, "not a board line"
    monkeypatch.setattr(rg, "chip_widening", judge)

    def check_time():
        if runs:
            raise BudgetExceeded("time budget exhausted after 361s (widening check)")
    api, _, raw_bytes = upstream(pio=PIO)
    proof = widening_proof.provable(root / FMD, {"esp32-c3": [RELEASE_PAGE], "esp32-c6": [PIO_LINE]}, TODAY,
                                    catalog=board_alias.atlas_boards(root), api=api, raw_bytes=raw_bytes,
                                    check_time=check_time)
    assert len(runs) == 1
    assert (proof.chips, proof.unreadable) == ([], True)
    assert any("tick budget ran out" in n for n in proof.notes), proof.notes


def test_the_stage_checks_the_ticks_clock_before_each_guard_evaluation(root, monkeypatch):
    clock = [0.0]
    runs = []

    def judge(*a, **k):
        runs.append(a)
        clock[0] = 1000.0                                                # one PlatformIO run spends the tick's time
        return None, "not a board line"
    monkeypatch.setattr(rg, "chip_widening", judge)
    api, raw, raw_bytes = upstream(pio=PIO, asset="seed_m5stack-cardputer.bin")
    b = Budget(clock=lambda: clock[0])
    gh = b.wrap(lambda *a: SimpleNamespace(returncode=0, stdout=json.dumps(api(a[1]))))
    ctx = tick.TickContext(root=root, ledger_path=root / "jr" / "proposed_ledger.json", now=NOW, gh=gh,
                           git=lambda *a: None, budget=b, dry_run=False, env={})
    res = sb.run(ctx, budget=1, raw=raw, raw_bytes=raw_bytes, only=["seed"])
    assert len(runs) == 1, runs                                          # c6 judged, s3 never
    assert "tick budget ran out" in res.summary and FMD not in res.paths
