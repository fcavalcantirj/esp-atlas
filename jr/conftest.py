"""Shared jr/ test fixtures."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import admit_sources
import board_alias
import board_names
import demand_closure
import derive
import device_evidence
import drain
import stage_admit
import tick
import tools
import widening_proof

FROZEN_CATALOG = Path(__file__).resolve().parent / "fixtures" / "catalog" / "boards-2026-12-16.json"


@pytest.fixture
def frozen_catalog(monkeypatch):
    """The catalog's boards as they stood on 2026-12-16 (main 4c440f45), for the oracles hand-verified
    against it (SPEC-firmware-board-mapping.md §6). board_alias.atlas_boards() on this repo returns the
    snapshot, so a board added later (a demand PR's own record) never changes what those oracles expect;
    any other root (a test's tmp tree) still reads its own files. Refreshing the snapshot is a reviewed
    change that re-verifies the oracles, never a side effect of a new board."""
    frozen = json.loads(FROZEN_CATALOG.read_text(encoding="utf-8"))
    real = board_alias.atlas_boards
    repo = Path(board_alias.REPO).resolve()

    def atlas_boards(root=None):
        if root is None or Path(root).resolve() == repo:
            return {k: {**v, "aka": list(v["aka"])} for k, v in frozen.items()}
        return real(root)

    monkeypatch.setattr(board_alias, "atlas_boards", atlas_boards)
    board_names.clear_caches()
    yield frozen
    board_names.clear_caches()


@pytest.fixture(autouse=True)
def _isolated_tick_lock(tmp_path, monkeypatch):
    """Every real-run tick under pytest takes its overlap lock in tmp_path, never the box's lock
    file: a test run must neither block nor be blocked by a live hourly tick on the same machine."""
    monkeypatch.setattr(tick, "DEFAULT_TICK_LOCK", tmp_path / "jr-tick-run.lock")


@pytest.fixture(autouse=True)
def _no_ewt_source(request, monkeypatch):
    """The admit lane's extra sources (jr/admit_sources.py) each cost one search call per tick: off for every
    test except the module that tests each one (jr/test_admit_sources.py, jr/test_admit_discover.py's
    `live_discover` fixture), so the other suites keep their exact call counts and summaries."""
    if request.module.__name__ != "test_admit_sources":
        monkeypatch.setattr(admit_sources, "fetch_ewt", lambda gh, now, src: ([], None))
    monkeypatch.setattr(admit_sources, "fetch_discover", lambda gh, now, root, src: ([], None, None))   # test_admit_discover undoes it


@pytest.fixture(autouse=True)
def _no_live_device_evidence(monkeypatch):
    """No jr test reaches GitHub. derive's default network effects raise (a test that forgets to
    inject `api`/`raw` sees its reads fail — derive._Calls turns that into an unreadable result,
    so the candidate is skipped, never fetched), and the drain's live device-build
    evidence check (jr/device_evidence.py) passes by default so the gates a drain test targets stay
    the only ones that bite; tests of that gate inject `evidence=` or patch it themselves. The
    gate's GET of a release asset is offline the same way, and so is the demand closure's live
    catalog search (demand_closure.default_fetch, the daily run's default getter), and so is the
    boardmap stage's socs widening check (widening_proof.default_raw_bytes: no verdict, no widening)."""
    monkeypatch.setattr(demand_closure, "_urlopen", _offline)
    monkeypatch.setattr(widening_proof, "default_raw_bytes", _offline)
    monkeypatch.setattr(derive, "default_api", _offline)
    monkeypatch.setattr(derive, "default_raw", _offline)
    monkeypatch.setattr(device_evidence, "default_fetch", _offline)
    monkeypatch.setattr(drain, "default_device_evidence",
                        lambda owner_repo, ref: {"ok": True, "verdict": device_evidence.ESP_TARGET, "kind": "arduino_sketch",
                                                 "url": None, "calls": 0, "notes": [], "ambiguous": []})


@pytest.fixture(autouse=True)
def _no_live_homepage_check(monkeypatch):
    """Admit fetches an editorial homepage before it counts (stage_admit.default_homepage_check, 2026-12-13). Offline
    in every test: the check raises, which the stage reads as INCONCLUSIVE (today's behaviour); a test about the check
    passes its own `homepage_check`."""
    monkeypatch.setattr(stage_admit, "default_homepage_check", _offline)


def _offline(*a, **k):
    raise RuntimeError("live network in a jr test: inject api/raw/head")


# The ESP fqbn `esp_sketch_raw` serves for every sketch.yaml.
ESP_SKETCH_YAML = "default_fqbn: esp32:esp32:m5stack_cardputer\n"


@pytest.fixture
def esp_sketch_raw(monkeypatch):
    """derive.default_raw (the stages' raw reader when a test passes none) serves every
    `sketch.yaml` as an ESP fqbn; any other read stays offline."""
    def raw(url):
        if url.endswith("/sketch.yaml"):
            return ESP_SKETCH_YAML
        return _offline(url)
    monkeypatch.setattr(derive, "default_raw", raw)


@pytest.fixture
def tmp_atlas(tmp_path, monkeypatch):
    """A throwaway copy of data/ that authoring writes into and the real guard validates — a test
    must never write into the real atlas (a killed run used to leave its fixture in data/).
    ESP_ATLAS_REPO_ROOT points the guard subprocess at the copy; scripts/, apps/ and schema/
    are read-only, so they're symlinked. Returns the copy's root."""
    repo = tools.REPO
    shutil.copytree(repo / "data", tmp_path / "data")
    for d in ("scripts", "apps", "schema"):
        (tmp_path / d).symlink_to(repo / d)
    monkeypatch.setenv("ESP_ATLAS_REPO_ROOT", str(tmp_path))
    monkeypatch.setattr(tools, "REPO", tmp_path)
    monkeypatch.setattr(tools, "FIRMWARE_DIR", tmp_path / "data" / "firmware")
    monkeypatch.setattr(tools, "BOARDS_DIR", tmp_path / "data" / "boards")
    monkeypatch.setattr(tools, "SOCS_DIR", tmp_path / "data" / "socs")
    monkeypatch.setattr(tools, "MODULES_DIR", tmp_path / "data" / "modules")
    return tmp_path


@pytest.fixture(scope="session")
def _test_cert(tmp_path_factory):
    import fake_https
    return fake_https.write_cert(tmp_path_factory.mktemp("tls"))


@pytest.fixture
def https_server(_test_cert):
    """A local HTTPS server (jr/fake_https.py) with fresh routes; `.seams()` reaches it."""
    import fake_https
    server = fake_https.Server(*_test_cert)
    yield server
    server.close()


def pytest_collection_modifyitems(config, items):
    """A `sandbox`-marked test needs jr/image_sandbox.py's real bwrap sandbox. On a host that cannot
    build it (no bwrap, user namespaces refused — the stock GitHub ubuntu runner) it is SKIPPED with
    that reason, never passed: `pytest -rs` lists every one. The fail-closed behaviour such a host
    must show is jr/test_image_sandbox_fail_closed.py, which is not marked and always runs."""
    marked = [item for item in items if item.get_closest_marker("sandbox")]
    if not marked:
        return
    import image_sandbox
    why = image_sandbox.unavailable_reason()
    if why:
        skip = pytest.mark.skip(reason=f"needs the bwrap image sandbox, unavailable on this host: {why}")
        for item in marked:
            item.add_marker(skip)



@pytest.fixture(autouse=True)
def _the_drains_evidence_gate_never_reaches_the_network(monkeypatch):
    """drain.author_selected runs the receipt guard's live check (2026-11-21), and stage_admit runs the same read
    through the tick's counted readers for a build-file board (2026-12-10). No test may read a real upstream by
    accident: a call with the guard's own network readers is "unreadable" here (no receipt; the drain writes the
    recipe as before, admit defers the firmware); a call with the test's own api/raw fakes reads them. A raw reader the stage wraps itself (derive.default_raw when a
    test passed none) is offline too: _no_live_device_evidence makes it raise, and jr/test_stage_admit.py proves the
    stage then returns None (no verdict). A test about
    the check may still stub live_sources itself or pass its own gate."""
    import sys as _sys
    from pathlib import Path as _Path
    scripts = str(_Path(__file__).resolve().parent.parent / "scripts")
    if scripts not in _sys.path:
        _sys.path.insert(0, scripts)
    import receipt_guard
    original = receipt_guard.live_sources
    net_api, net_raw = receipt_guard.default_api, receipt_guard.default_raw   # captured: a later patch of the name
                                                                             # does not change what an omitted arg holds

    def offline_only(owner_repo, api=net_api, raw=net_raw):
        if api is net_api or raw is net_raw:
            raise receipt_guard.Unreadable("this test did not stub the live evidence check (a real upstream read)")
        return original(owner_repo, api=api, raw=raw)
    monkeypatch.setattr(receipt_guard, "live_sources", offline_only)
