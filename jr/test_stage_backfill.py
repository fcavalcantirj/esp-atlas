"""Tests for jr/stage_backfill.py — the Track A (finite backfill) tick stage.
The per-board writer (board_backfill.backfill_board) is faked; this validates the STAGE
wrapper: budget cap, complete-skip (no fetch), path collection, StageResult."""
from __future__ import annotations

import datetime as dt

import board_backfill
import stage_backfill


class FakeBudget:
    def __init__(self, calls=100, seconds=10_000):
        self._calls, self._seconds = calls, seconds

    def wrap(self, fn, label):
        return fn

    def remaining_calls(self):
        return self._calls

    def remaining_seconds(self):
        return self._seconds


class Ctx:
    def __init__(self, root, budget=None):
        self.root = root
        self.now = dt.datetime(2026, 9, 8, 12, 0)
        self.budget = budget or FakeBudget()
        self.dry_run = False


def _mk_boards(root, names):
    _mk_brand_boards(root, "espressif", names)


def _mk_brand_boards(root, brand, names):
    d = root / "data" / "boards" / brand
    d.mkdir(parents=True, exist_ok=True)
    for n in names:
        bd = d / n
        bd.mkdir()
        (bd / "board.md").write_text(
            f"---\nid: {n}\ntype: board\nbrand: {brand}\nsoc: esp32-s3\n---\n\nbody\n")


def _fake_backfill(statuses, monkeypatch):
    def fake_bb(path, data_root, fetch, today, write=True, fields=None):
        bid = path.parent.name
        st = statuses[bid]
        base = {"board_id": bid, "status": st}
        if st == "backfilled":
            return {**base, "written": ["download_mode"], "omitted": []}
        if st == "skipped":
            return {**base, "reason": "doc-unreachable"}
        return base  # complete
    monkeypatch.setattr(board_backfill, "backfill_board", fake_bb)


def test_budget_caps_attempts_and_complete_boards_are_free(tmp_path, monkeypatch):
    _mk_boards(tmp_path, ["b1", "b2", "b3", "b4"])
    # b1 complete (free), b2/b3 backfilled, b4 backfilled — budget 2 attempts
    _fake_backfill({"b1": "complete", "b2": "backfilled", "b3": "backfilled", "b4": "backfilled"}, monkeypatch)
    res = stage_backfill.run(Ctx(tmp_path), budget=2)
    assert res.name == "backfill"
    # b1 complete skipped for free; b2,b3 fill and hit the budget; b4 never attempted
    assert res.paths == ["data/boards/espressif/b2/board.md", "data/boards/espressif/b3/board.md"]
    assert "backfilled 2" in res.summary


def test_skipped_boards_count_against_budget(tmp_path, monkeypatch):
    _mk_boards(tmp_path, ["b1", "b2", "b3"])
    _fake_backfill({"b1": "skipped", "b2": "backfilled", "b3": "backfilled"}, monkeypatch)
    res = stage_backfill.run(Ctx(tmp_path), budget=2)   # b1 skip + b2 fill = 2 attempts; b3 not reached
    # the skipped b1 is cooled down, and that decision ships with the tick (jr/board_cooldown.json)
    assert res.paths == ["data/boards/espressif/b2/board.md", "jr/board_cooldown.json"]
    assert "backfilled 1, skipped 1" in res.summary


def test_worklist_rotates_across_ticks_so_it_never_sticks(tmp_path, monkeypatch):
    import re
    _mk_boards(tmp_path, [f"b{i}" for i in range(8)])
    _fake_backfill({f"b{i}": "skipped" for i in range(8)}, monkeypatch)  # all un-groundable
    seen = set()
    for hour in (0, 1, 2, 3):   # consecutive hourly ticks
        ctx = Ctx(tmp_path)
        ctx.now = dt.datetime(2026, 9, 8, hour, 0)
        res = stage_backfill.run(ctx, budget=2)
        seen.update(re.findall(r"b\d", res.summary))
    # sorted+no-rotation would re-hit only b0/b1 every tick; rotation must cover the rest
    assert len(seen) >= 6, seen


def _mk_board(root, brand, name, extra=""):
    bd = root / "data" / "boards" / brand / name
    bd.mkdir(parents=True)
    (bd / "board.md").write_text(f"---\nid: {name}\ntype: board\nbrand: {brand}\nsoc: esp32-s3\n{extra}---\n\nbody\n")


_COMPLETE = "download_mode: {method: boot-button}\nusb_serial: native\ngetting_started: x\n"   # every field espressif can ground


def _404(url):
    return {"ok": False, "status": 404, "error": "HTTP 404"}


def _attempted_by_hour(tmp_path, monkeypatch, hours, budget=2, cooldown=None):
    """The boards each hourly tick ATTEMPTS (the real per-board writer, every fetch 404). Each hour starts from the same
    jr/board_cooldown.json (`cooldown`, else none), not the one the hour before wrote: a tick's cooldown ships in its own
    tick PR, which is still open when the next tick runs (2026-12-05, ticks #2474-#2478)."""
    import board_cooldown
    real = board_backfill.backfill_board
    by_hour, now = {}, {}

    def recording(path, *a, **kw):
        entry = real(path, *a, **kw)
        if entry["status"] != "complete":
            by_hour.setdefault(now["hour"], []).append(path.parent.name)
        return entry
    monkeypatch.setattr(board_backfill, "backfill_board", recording)
    summaries = {}
    for hour in hours:
        cooldown_path = tmp_path / board_cooldown.RELPATH
        cooldown_path.unlink(missing_ok=True)
        if cooldown is not None:
            # saved with the test's own clock: save() drops records that have expired by `now`, and the real clock
            # crossed the fixture's 2026-12-04 + 7 d expiry on 2026-12-11 00:00Z, failing this file on every CI run
            board_cooldown.save(cooldown, cooldown_path, now=dt.datetime(2026, 12, 5, 0, 0))
        ctx = Ctx(tmp_path)
        ctx.now = now["hour"] = dt.datetime(2026, 12, 5, hour, 0)
        summaries[hour] = stage_backfill.run(ctx, budget=budget, fetch=_404).summary
        by_hour.setdefault(now["hour"], [])
    return [by_hour[dt.datetime(2026, 12, 5, h, 0)] for h in hours], summaries


def test_consecutive_hours_attempt_disjoint_boards_when_complete_boards_lead_the_list(tmp_path, monkeypatch):
    # 2026-12-05 03Z-07Z [REAL]: the rotation started inside the complete (espressif) run of the sorted list, complete
    # boards cost nothing, so every tick walked to the same first two boards needing work: 0 filled, 16 attempts wasted.
    # The rotation is over the boards that need work, so consecutive hours never repeat a board while there are enough.
    for name in ("a-complete", "b-complete"):
        _mk_board(tmp_path, "espressif", name, _COMPLETE)
    for name in ("c-need", "d-need", "e-need", "f-need"):
        _mk_board(tmp_path, "espressif", name)
    attempted, _ = _attempted_by_hour(tmp_path, monkeypatch, range(6))
    assert all(len(a) == 2 for a in attempted), attempted
    for h in range(5):
        assert not set(attempted[h]) & set(attempted[h + 1]), (h, attempted)
    assert set(attempted[0]) | set(attempted[1]) == {"c-need", "d-need", "e-need", "f-need"}, attempted


def test_a_cooling_board_is_off_the_worklist_and_never_attempted(tmp_path, monkeypatch):
    import board_cooldown
    for name in ("a-complete", "b-complete"):
        _mk_board(tmp_path, "espressif", name, _COMPLETE)
    for name in ("c-need", "d-cooling", "e-need", "f-need", "g-need"):
        _mk_board(tmp_path, "espressif", name)
    cooldown = board_cooldown.load(tmp_path / board_cooldown.RELPATH)
    board_cooldown.record(cooldown, "d-cooling", "nothing-groundable", {}, now=dt.datetime(2026, 12, 4, 0, 0),
                          url="https://docs.espressif.com/x")
    attempted, summaries = _attempted_by_hour(tmp_path, monkeypatch, range(4), cooldown=cooldown)
    assert all("d-cooling" not in a and len(a) == 2 for a in attempted), attempted
    for h in range(3):
        assert not set(attempted[h]) & set(attempted[h + 1]), (h, attempted)
    assert all("cooling 1" in s for s in summaries.values()), summaries


def test_the_worklist_pre_pass_agrees_with_the_writer_on_every_catalog_board():
    # The rotation is decided before any fetch: a board is on the worklist exactly when backfill_board would not
    # call it complete. Checked on every real board of a registered brand (a complete board must fetch nothing).
    from pathlib import Path
    repo = Path(__file__).resolve().parent.parent

    def no_fetch(url):
        raise AssertionError(f"fetched {url} for a board the pre-pass called complete")
    checked = 0
    for brand in board_backfill.VENDOR_DOC_RESOLVERS:
        for path in sorted((repo / "data" / "boards" / brand).glob("*/board.md")):
            needs = stage_backfill._needs_work(path)
            entry = board_backfill.backfill_board(path, repo / "data", _404 if needs else no_fetch, "2026-12-05",
                                                  write=False, fields=stage_backfill.PUBLISHED_FIELDS)
            assert (entry["status"] != "complete") == needs, (path, entry["status"])
            checked += 1
    assert checked > 100


def test_stops_when_call_budget_is_exhausted(tmp_path, monkeypatch):
    _mk_boards(tmp_path, ["b1", "b2"])
    _fake_backfill({"b1": "backfilled", "b2": "backfilled"}, monkeypatch)
    res = stage_backfill.run(Ctx(tmp_path, FakeBudget(calls=0)), budget=5)
    assert res.paths == []
    assert "budget low" in res.summary


def test_run_reaches_m5stack_boards_and_backfills_getting_started(tmp_path):
    # REAL board_backfill (not faked) + an injected 200 fetch: proves the stage's worklist
    # now includes a REGISTERED non-Espressif vendor (m5stack). m5cardputer is a real board
    # id in board_backfill.M5STACK_DOC_PATHS, so its resolver yields a candidate URL and the
    # 200 fetch grounds getting_started. RED against the old espressif-only glob (which never
    # reaches m5stack -> res.paths == []).
    _mk_brand_boards(tmp_path, "m5stack", ["m5cardputer"])

    def fetch(url):
        return {"ok": True, "status": 200,
                "text": "<html><body><p>Getting started with M5Cardputer.</p></body></html>"}

    res = stage_backfill.run(Ctx(tmp_path), budget=4, fetch=fetch)
    assert res.paths == ["data/boards/m5stack/m5cardputer/board.md"]
    assert "m5cardputer" in res.summary
    # getting_started is always groundable once the doc resolves 200
    body = (tmp_path / "data/boards/m5stack/m5cardputer/board.md").read_text()
    assert "getting_started" in body


def test_brand_without_a_registered_resolver_is_not_in_the_worklist(tmp_path, monkeypatch):
    # A brand with NO resolver in VENDOR_DOC_RESOLVERS -> its boards must never be fed to the
    # per-board backfill, while espressif (registered) still is. (All 13 real brands now have
    # resolvers as of Slice 13, so a fictional unregistered brand pins the "no-resolver → never
    # fed" rule.)
    _mk_brand_boards(tmp_path, "espressif", ["esp32-c3-devkitc-2"])
    _mk_brand_boards(tmp_path, "noresolver-vendor", ["noresolver-vendor-esp32-s3-touch"])
    seen = []

    def fake_bb(path, data_root, fetch, today, write=True, fields=None):
        seen.append(str(path))
        return {"board_id": path.parent.name, "status": "skipped", "reason": "x"}

    monkeypatch.setattr(board_backfill, "backfill_board", fake_bb)
    stage_backfill.run(Ctx(tmp_path), budget=10)
    assert any(p.endswith("espressif/esp32-c3-devkitc-2/board.md") for p in seen)
    assert not any("noresolver-vendor" in p for p in seen)


def test_a_board_needs_a_call_for_each_of_its_four_sources(tmp_path, monkeypatch):
    # vendor page + its field-source page (jr/vendor_extractors) + PlatformIO manifest + Arduino-ESP32
    # boards.txt (G3b): with only three calls left the fourth source could not run, so the board is not started
    _mk_boards(tmp_path, ["b1"])
    _fake_backfill({"b1": "backfilled"}, monkeypatch)
    res = stage_backfill.run(Ctx(tmp_path, FakeBudget(calls=3)), budget=5)
    assert res.paths == []
    assert "budget low" in res.summary
    res = stage_backfill.run(Ctx(tmp_path, FakeBudget(calls=4)), budget=5)
    assert res.paths == ["data/boards/espressif/b1/board.md"]


def test_dry_run_writes_nothing_and_lists_every_would_be_write(tmp_path, monkeypatch):
    _mk_boards(tmp_path, ["b1", "b2"])
    asked = []

    def fake_bb(path, data_root, fetch, today, write=True, fields=None):
        asked.append(write)
        if path.parent.name == "b1":
            return {"board_id": "b1", "status": "backfilled", "written": ["usb_serial"], "omitted": [],
                    "values": {"usb_serial": "ch340"}}
        return {"board_id": "b2", "status": "skipped", "reason": "doc-unreachable"}
    monkeypatch.setattr(board_backfill, "backfill_board", fake_bb)
    ctx = Ctx(tmp_path)
    ctx.dry_run = True
    res = stage_backfill.run(ctx, budget=4)
    assert asked == [False, False]                       # the per-board writer is told not to write
    assert res.paths == []
    assert not (tmp_path / "jr" / "board_cooldown.json").exists()
    assert sorted(res.would_write, key=lambda w: w["path"]) == [
        {"path": "data/boards/espressif/b1/board.md", "field": "usb_serial", "value": "ch340"},
        {"path": "jr/board_cooldown.json", "field": "by_board.b2", "value": "doc-unreachable"},
    ]
    assert "would backfill 1" in res.summary and "would cool 1" in res.summary


def test_what_the_stage_publishes_passes_the_trusted_claims_gate(tmp_path):
    # Incident 0a6272058890 (PR #2146, 2026-11-27): the stage wrote `images` beside getting_started on
    # m5stack-core, and the trusted `claims` check (scripts/check_claims.py, owner-only) failed the board
    # "field not under the backfill gate: images". The real stage on the real board and vendor page must
    # publish only what that gate re-derives.
    # The input record is frozen (fixture, pre-backfill as on main at d9135134): the live catalog record gains
    # getting_started once a tick backfills it (PR #2166), after which the stage correctly only cools it.
    import shutil
    import sys
    from pathlib import Path
    repo = Path(__file__).resolve().parent.parent
    sys.path[:0] = [str(repo / "scripts"), str(repo / "apps" / "core" / "src")]
    import check_claims
    fixtures = repo / "jr" / "fixtures" / "board_backfill"
    rel = "data/boards/m5stack/m5stack-core/board.md"
    (tmp_path / rel).parent.mkdir(parents=True)
    shutil.copy(fixtures / "m5stack-core.board.md", tmp_path / rel)
    base = (tmp_path / rel).read_text()
    page = (fixtures / "m5stack-core-basic.html").read_text()
    url = board_backfill.VENDOR_DOC_RESOLVERS["m5stack"]("m5stack-core", "esp32")[0]

    def fetch(u):
        return {"ok": True, "status": 200, "text": page} if u == url else {"ok": False, "status": 404, "error": "HTTP 404"}
    ctx = Ctx(tmp_path)
    ctx.now = dt.datetime(2026, 11, 27, 5, 0)
    res = stage_backfill.run(ctx, budget=1, fetch=fetch)
    assert res.paths == [rel]
    verdict = check_claims.check_board_backfill(base, (tmp_path / rel).read_text(), repo / "data", fetch, "2026-11-27")
    assert verdict["verdict"] == check_claims.PASS, verdict


def test_the_stage_publishes_exactly_the_fields_the_trusted_gate_re_derives():
    import sys
    from pathlib import Path
    repo = Path(__file__).resolve().parent.parent
    sys.path[:0] = [str(repo / "scripts"), str(repo / "apps" / "core" / "src")]
    import check_claims
    # platformio_definitions (2026-12-16) is written by the stage's linker, not by a vendor page
    assert set(stage_backfill.PUBLISHED_FIELDS) | {stage_backfill.LINKED_FIELD} == set(check_claims.BACKFILL_FIELDS)


def test_the_stage_publishes_a_photo_under_an_existing_pinout_and_the_gate_re_derives_it(tmp_path):
    # 2026-12-05: 60 boards have a pinout and no photo; the photo resolver writes into their existing images block
    import shutil
    import sys
    from pathlib import Path
    repo = Path(__file__).resolve().parent.parent
    sys.path[:0] = [str(repo / "scripts"), str(repo / "apps" / "core" / "src")]
    import check_claims
    fixtures = repo / "jr" / "fixtures" / "doc_resolvers" / "adafruit"
    rel = "data/boards/adafruit/adafruit-feather-esp32-s2-tft/board.md"
    (tmp_path / rel).parent.mkdir(parents=True)
    shutil.copy(fixtures / "adafruit-feather-esp32-s2-tft.board.md", tmp_path / rel)
    base = (tmp_path / rel).read_text()
    page = (fixtures / "adafruit-feather-esp32-s2-tft.html").read_text()
    url = "https://www.adafruit.com/product/5300"

    def fetch(u):
        return {"ok": True, "status": 200, "text": page} if u == url else {"ok": False, "status": 404, "error": "HTTP 404"}
    ctx = Ctx(tmp_path)
    ctx.now = dt.datetime(2026, 12, 5, 5, 0)
    res = stage_backfill.run(ctx, budget=1, fetch=fetch)
    assert res.paths == [rel]
    fm, _ = board_backfill.parse_frontmatter(tmp_path / rel)
    assert fm["images"]["photo"] == "https://www.adafruit.com/images/480x360/5300-06.jpg"
    assert fm["images"]["pinout"].endswith("Adafruit_ESP32-S2_TFT_Feather_Pinout.png?1645048115")
    verdict = check_claims.check_board_backfill(base, (tmp_path / rel).read_text(), repo / "data", fetch, "2026-12-05")
    assert verdict is not None and verdict["verdict"] == check_claims.PASS, verdict


# --- the board -> PlatformIO definition links (2026-12-16, part B of SPEC-board-backfill-vendors "Amendment 2026-12-16")

import hashlib  # noqa: E402
import io  # noqa: E402
import shutil  # noqa: E402
import tarfile  # noqa: E402
from pathlib import Path  # noqa: E402

import platformio_link  # noqa: E402

PRODUCT = "https://acme.example/products/acme-s3"


def _tarball(manifests: dict) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for did, raw in manifests.items():
            info = tarfile.TarInfo(f"platform-espressif32-x/boards/{did}.json")
            info.size = len(raw)
            t.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


def _registry(defs: dict):
    """A fake getter: both lineages' tarballs hold `defs` ({definition id: product url}); it counts its calls."""
    tgz = _tarball({d: json_bytes(u) for d, u in defs.items()})
    calls = []
    def get(url):
        calls.append(url)
        return tgz
    get.calls = calls
    return get


def json_bytes(url):
    import json
    return json.dumps({"url": url, "build": {"mcu": "esp32s3"}}).encode()


def _acme(root, bid, urls, extra=""):
    d = root / "data" / "boards" / "acme" / bid
    d.mkdir(parents=True)
    src = "".join(f"- field: '*'\n  url: {u}\n  verified: '2026-01-01'\n" for u in urls)
    (d / "board.md").write_text(f"---\nid: {bid}\ntype: board\nbrand: acme\nname: {bid}\nsoc: esp32-s3\n{extra}"
                                f"sources:\n{src}---\n\nBody.\n", encoding="utf-8")
    return d / "board.md"


def _gate(base_root, rel, head_text, get):
    import sys
    repo = Path(__file__).resolve().parent.parent
    sys.path[:0] = [str(repo / "scripts"), str(repo / "apps" / "core" / "src")]
    import check_claims
    manifests, _ = platformio_link.fetch(get)
    return check_claims.check_board_backfill((base_root / rel).read_text(encoding="utf-8"), head_text,
                                             base_root / "data", lambda u: {"ok": False, "status": 404}, "2026-12-16",
                                             manifests=manifests)


def test_the_stage_links_a_board_with_evidence_and_the_trusted_gate_re_derives_it(tmp_path):
    main = tmp_path / "main"
    _acme(main, "acme-s3", [PRODUCT])
    tick_root = tmp_path / "tick"
    shutil.copytree(main, tick_root)
    get = _registry({"acme_s3": PRODUCT})
    res = stage_backfill.run(Ctx(tick_root), budget=0, link_get=get)
    rel = "data/boards/acme/acme-s3/board.md"
    assert res.paths == [rel] and res.counts["linked"] == 1 and "linked 1" in res.summary
    assert len(get.calls) == len(platformio_link.LINEAGES)                    # one tarball per lineage
    head = (tick_root / rel).read_text(encoding="utf-8")
    assert _gate(main, rel, head, get)["verdict"] == "PASS"
    assert _gate(main, rel, board_backfill.gated_only((main / rel).read_text(encoding="utf-8"), head), get)["verdict"] == "PASS"


def test_links_are_planned_on_the_catalog_the_tick_found_never_on_its_own_vendor_writes(tmp_path, monkeypatch):
    """A vendor write this tick that cites the product page is evidence main does not hold yet: the gate would omit
    the link, so the stage must not write it."""
    _acme(tmp_path, "acme-s3", ["https://acme.example/docs"])
    monkeypatch.setattr(board_backfill, "VENDOR_DOC_RESOLVERS", {**board_backfill.VENDOR_DOC_RESOLVERS, "acme": lambda *a: []})
    def fake_bb(path, data_root, fetch, today, write=True, fields=None):
        text = path.read_text(encoding="utf-8").replace("sources:\n", f"usb_serial: native\nsources:\n", 1)
        path.write_text(text.replace("---\n\nBody.", f"- field: usb_serial\n  url: {PRODUCT}\n  verified: '2026-12-16'\n---\n\nBody.", 1))
        return {"board_id": path.parent.name, "status": "backfilled", "written": ["usb_serial"], "omitted": []}
    monkeypatch.setattr(board_backfill, "backfill_board", fake_bb)
    monkeypatch.setattr(stage_backfill, "_needs_work", lambda p: True)
    res = stage_backfill.run(Ctx(tmp_path), budget=1, link_get=_registry({"acme_s3": PRODUCT}))
    assert res.counts["linked"] == 0 and res.counts["filled"] == 1
    assert "platformio_definitions" not in (tmp_path / "data/boards/acme/acme-s3/board.md").read_text(encoding="utf-8")


def test_a_tick_links_at_most_link_per_tick_boards_and_never_one_already_linked(tmp_path):
    n = stage_backfill.LINK_PER_TICK + 2
    for i in range(n):
        _acme(tmp_path, f"acme-{i}", [f"{PRODUCT}-{i}"])
    linked = f"platformio_definitions:\n- id: acme_0\n  platform_package: x\n  manifest_digest: {'a' * 64}\n"
    (tmp_path / "data/boards/acme/acme-0/board.md").write_text(
        (tmp_path / "data/boards/acme/acme-0/board.md").read_text().replace("sources:", linked + "sources:", 1))
    res = stage_backfill.run(Ctx(tmp_path), budget=0, link_get=_registry({f"acme_{i}": f"{PRODUCT}-{i}" for i in range(n)}))
    assert res.counts["linked"] == stage_backfill.LINK_PER_TICK
    assert "data/boards/acme/acme-0/board.md" not in res.paths
    assert res.paths == [f"data/boards/acme/acme-{i}/board.md" for i in range(1, 1 + stage_backfill.LINK_PER_TICK)]


def test_unreadable_manifests_link_nothing_and_say_why(tmp_path):
    _acme(tmp_path, "acme-s3", [PRODUCT])
    def down(url):
        raise OSError("HTTP 503")
    res = stage_backfill.run(Ctx(tmp_path), budget=0, link_get=down)
    assert res.paths == [] and res.counts["linked"] == 0 and "registry manifests unreadable" in res.summary


def test_a_dry_run_lists_each_would_be_link_and_writes_nothing(tmp_path):
    p = _acme(tmp_path, "acme-s3", [PRODUCT])
    before = p.read_text(encoding="utf-8")
    ctx = Ctx(tmp_path)
    ctx.dry_run = True
    res = stage_backfill.run(ctx, budget=0, link_get=_registry({"acme_s3": PRODUCT}))
    assert p.read_text(encoding="utf-8") == before and res.paths == []
    assert [w["field"] for w in res.would_write] == ["platformio_definitions"]


def test_without_a_registry_getter_the_stage_links_nothing(tmp_path):
    _acme(tmp_path, "acme-s3", [PRODUCT])
    res = stage_backfill.run(Ctx(tmp_path), budget=0)
    assert res.paths == [] and res.counts["linked"] == 0


def test_the_hourly_tick_hands_the_stage_the_real_registry_getter(monkeypatch):
    import tick
    got = {}
    monkeypatch.setattr(stage_backfill, "run", lambda ctx, **kw: got.update(kw))
    stage = tick.hourly_stages({"backfill": 2, "firmware": 0})[0]
    stage(object())
    assert got == {"budget": 2, "link_get": platformio_link._get}


def _vendor_writes(monkeypatch, per_board):
    """Every acme board is on the worklist and its vendor step writes `per_board` fields (the file is left alone)."""
    wrote = ["download_mode", "usb_serial", "getting_started", "dimensions_mm", "images"][:per_board]
    monkeypatch.setattr(board_backfill, "VENDOR_DOC_RESOLVERS", {**board_backfill.VENDOR_DOC_RESOLVERS, "acme": lambda *a: []})
    monkeypatch.setattr(board_backfill, "backfill_board", lambda path, data_root, fetch, today, write=True, fields=None:
                        {"board_id": path.parent.name, "status": "backfilled", "written": list(wrote), "omitted": []})
    monkeypatch.setattr(stage_backfill, "_needs_work", lambda p: True)


def test_links_fill_only_the_room_the_vendor_fields_leave_under_the_merger_s_per_pr_cap(tmp_path, monkeypatch):
    """Review BLOCK of #2901: three vendor boards x three fields = 9; four planned links would make 13, over the 12
    jr-data-merge takes in one backfill PR, so the whole PR would stall. Three links fit; the fourth waits."""
    n = stage_backfill.LINK_PER_TICK + 2
    for i in range(n):
        _acme(tmp_path, f"acme-{i}", [f"{PRODUCT}-{i}"])
    _vendor_writes(monkeypatch, 3)
    res = stage_backfill.run(Ctx(tmp_path), budget=3, link_get=_registry({f"acme_{i}": f"{PRODUCT}-{i}" for i in range(n)}))
    assert res.counts["filled"] == 3
    assert res.counts["linked"] == stage_backfill.FIELDS_PER_PR - 9 == 3
    assert "held 1" in res.summary


def test_a_tick_whose_vendor_fields_fill_the_cap_links_nothing(tmp_path, monkeypatch):
    for i in range(4):
        _acme(tmp_path, f"acme-{i}", [f"{PRODUCT}-{i}"])
    _vendor_writes(monkeypatch, 3)
    res = stage_backfill.run(Ctx(tmp_path), budget=4, link_get=_registry({f"acme_{i}": f"{PRODUCT}-{i}" for i in range(4)}))
    assert res.counts["filled"] == 4 and res.counts["linked"] == 0
    for i in range(4):
        assert "platformio_definitions" not in (tmp_path / f"data/boards/acme/acme-{i}/board.md").read_text(encoding="utf-8")


def test_the_stage_s_per_pr_cap_is_the_merger_s():
    import sys
    repo = Path(__file__).resolve().parent.parent
    sys.path[:0] = [str(repo / "scripts"), str(repo / "apps" / "core" / "src")]
    import data_merge
    assert stage_backfill.FIELDS_PER_PR == data_merge.MAX_FIELDS_PER_PR
