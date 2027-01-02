"""The lab's never-ending loop on the runner (S5; the owner's framing: "a process on the raspberry that gets jobs from
somewhere (json, db, PRs), NO LLM involved in the never-ending loop").

- jr/lab/publish.py writes the recipe's `tested` (+ its rail when the recipe has none, + two appended sources rows) so
  that main's own scripts/check_lab.py passes it, and opens ONE jr/lab-<stamp> PR: the log and result first, then the
  recipe naming that first commit's sha in its immutable log URL;
- jr/lab/service.py picks the next queue item for a present, healthy board whose recipe has no open lab PR, runs it,
  publishes boots/broken, records needs_operator (nudged once) and parks an item inconclusive twice;
- no module the lab runs imports a model client.
"""
from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

import check_lab
from lab import nudge, publish, service, status

JR = Path(__file__).resolve().parent
REPO = JR.parent
BASE = (REPO / "scripts" / "fixtures" / "lab" / "base_recipe.md").read_text()
IMAGE = (JR / "fixtures" / "esp_image" / "merged_s3_md5.bin").read_bytes()
SHA = hashlib.sha256(IMAGE).hexdigest()
ASSET = "https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin"
CLEAN = (JR / "fixtures" / "lab" / "cardputer-adv-launcher-2.8.0-clean.log").read_text()
SERIAL = "70:AF:09:DF:B4:FC"
BOARDS = {"boards": [{"serial": SERIAL, "board": "m5cardputer-adv", "soc": "esp32-s3", "flash_mb": 8}]}
RESULT = {"recipe": "m5cardputer-adv__unigeek", "board": "m5cardputer-adv", "board_serial": SERIAL, "status": "boots",
          "version": "1.9.0", "asset_url": ASSET, "sha256": SHA, "offset": "0x0", "run": "20261201T000000Z",
          "log": "20261201T000000Z.log", "capture_seconds": 30, "resets": 1, "as_of": "2026-12-01"}


def log_text():
    return (f"# esp-atlas lab capture\n# recipe {RESULT['recipe']} board m5cardputer-adv serial {SERIAL}\n# asset {ASSET}\n"
            f"# sha256 {SHA}\n# run r status boots resets 1 capture 30s\n" + CLEAN)


# --- the recipe edit passes main's own checker ------------------------------------------------------------------------
def test_the_written_recipe_passes_check_lab_with_its_rail_and_sources():
    log_url = publish.log_url("a" * 40, RESULT)
    head = publish.apply_tested(BASE, RESULT, log_url)
    fetch = lambda url: {ASSET: IMAGE, log_url: log_text().encode()}[url]          # noqa: E731
    r = check_lab.check_recipe(BASE, head, boards=BOARDS, fetch=fetch)
    assert r["result"] == check_lab.PASS, r
    assert f"bin_url: {ASSET}" in head and "- field: tested.log_url" in head


@pytest.mark.parametrize("version", [None, "", "None"])
def test_a_result_without_a_real_version_is_never_published(version):
    """#2301 review: a missing version must stop the publish, never become the text 'None' in a public fact."""
    bad = {**RESULT, "version": version}
    with pytest.raises(ValueError):
        publish.apply_tested(BASE, bad, publish.log_url("a" * 40, bad))


def test_a_retest_replaces_tested_and_only_appends_sources():
    first = publish.apply_tested(BASE, RESULT, publish.log_url("a" * 40, RESULT))
    newer = {**RESULT, "version": "1.9.1", "as_of": "2026-12-08"}
    second = publish.apply_tested(first, newer, publish.log_url("b" * 40, newer))
    assert second.count("tested:\n") == 1 and "version: '1.9.1'" in second
    assert second.count("- field: tested.log_url") == 2                            # history kept, append-only


def test_a_broken_result_writes_tested_and_no_flash_path():
    """2026-12-10: #2389/#2392 carried a release-bin rail beside `tested.status: broken`; the site blocks installs on the
    recipe's `status` only. A broken result now adds `tested` and its two sources rows, never a rail, and main's own
    check_lab passes the head."""
    broken = {**RESULT, "status": "broken", "resets": 705}                       # the loop log's first capture
    log_url = publish.log_url("a" * 40, broken)
    head = publish.apply_tested(BASE, broken, log_url)
    assert "status: 'broken'" in head and "bin_url" not in head and "flash.bin_url" not in head
    assert head.count("- field: tested.") == 2 and "flash:\n  method: release-bin\n" in head       # the base's flash block untouched
    loop = (JR / "fixtures" / "lab" / "cardputer-adv-corrupted-bootloop.log").read_text()
    # the runner's shape for broken: the first capture, then the second flash's that reproduced it
    log = log_text().replace("status boots resets 1", "status broken resets 705").replace(
        CLEAN, loop + check_lab.CAPTURE_SEPARATOR + loop)
    r = check_lab.check_recipe(BASE, head, boards=BOARDS, fetch=lambda url: {ASSET: IMAGE, log_url: log.encode()}[url])
    assert r["result"] == check_lab.PASS, r


def test_a_broken_result_on_a_recipe_that_already_carries_this_rail_is_refused():
    """The lab never retracts a rail a person (or an earlier boot) put there: broken on an existing rail is parked
    (RailConflict), the daily lab line names it, a person decides."""
    railed = BASE.replace("  method: release-bin\n", f"  method: release-bin\n  bin_url: {ASSET}\n  offset: '0x0'\n")
    broken = {**RESULT, "status": "broken", "resets": 24}
    with pytest.raises(publish.RailConflict, match="broken on an existing rail"):
        publish.apply_tested(railed, broken, publish.log_url("a" * 40, broken))
    boots = publish.apply_tested(railed, RESULT, publish.log_url("a" * 40, RESULT))           # boots on that rail: fine
    assert "status: 'boots'" in boots and boots.count("bin_url") == 1


def test_a_recipe_whose_rail_is_another_asset_is_not_rewritten():
    other = BASE.replace("  method: release-bin\n", "  method: release-bin\n  bin_url: https://github.com/x/y/releases/download/1/z.bin\n")
    with pytest.raises(publish.RailConflict):
        publish.apply_tested(other, RESULT, publish.log_url("a" * 40, RESULT))


# --- the PR: two commits, the log's sha in the recipe ------------------------------------------------------------------
def _git(cwd, *a):
    return subprocess.run(["git", "-c", "user.email=jr@t", "-c", "user.name=jr", *a], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def clone(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "clone"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "-q", "-b", "main", str(work))
    rp = work / "data" / "recipes" / "m5cardputer-adv__unigeek" / "recipe.md"
    rp.parent.mkdir(parents=True)
    rp.write_text(BASE)
    _git(work, "add", ".")
    _git(work, "commit", "-qm", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "-q", "origin", "main")
    return work


def test_publish_opens_one_lab_pr_whose_recipe_names_the_log_commit(clone, tmp_path):
    out = tmp_path / "labout" / "docs" / "lab" / "m5cardputer-adv" / "m5cardputer-adv__unigeek"
    out.mkdir(parents=True)
    (out / RESULT["log"]).write_text(log_text())
    (out / "result.json").write_text(json.dumps(RESULT))
    calls = []
    pr = publish.publish(clone, tmp_path / "labout", RESULT, now="2026-12-01T12:00:00Z",
                         gh=lambda *a: calls.append(a) or "https://github.com/o/r/pull/9", env={})
    branch = "jr/lab-20261201-1200"
    log_sha = _git(clone, "rev-parse", f"{branch}~1")
    recipe = _git(clone, "show", f"{branch}:data/recipes/m5cardputer-adv__unigeek/recipe.md")
    assert publish.log_url(log_sha, RESULT) in recipe
    assert _git(clone, "show", "--name-only", "--format=", f"{branch}~1").splitlines() == [
        "docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/20261201T000000Z.log",
        "docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/result.json"]
    assert _git(clone, "ls-remote", "origin", branch)                               # pushed
    (create,) = [c for c in calls if c[:2] == ("pr", "create")]
    assert "--label" in create and create[create.index("--label") + 1] == "jr-data"
    assert create[create.index("--head") + 1] == branch and create[create.index("--base") + 1] == "main"
    assert RESULT["recipe"] in create[create.index("--title") + 1] and pr.endswith("/9")
    assert _git(clone, "rev-parse", "--abbrev-ref", "HEAD") == "main"              # the clone is left on main


# --- the service's choices ---------------------------------------------------------------------------------------------
Q = [{"recipe": "a__x", "board": "b1", "sha256": "1" * 64, "release": "r1"},
     {"recipe": "a__y", "board": "b1", "sha256": "2" * 64, "release": "r1"},
     {"recipe": "c__z", "board": "b2", "sha256": "3" * 64, "release": "r1"}]
LISTED = {"boards": [{"serial": "s1", "board": "b1"}, {"serial": "s2", "board": "b2"}]}


def test_the_next_item_is_the_first_for_a_present_healthy_board_not_in_flight_or_parked():
    st = {"stranded": {}, "parked": {}}
    assert service.next_item(Q, LISTED, present={"s1", "s2"}, in_flight=set(), state=st)[0]["recipe"] == "a__x"
    assert service.next_item(Q, LISTED, present={"s1", "s2"}, in_flight={"a__x"}, state=st)[0]["recipe"] == "a__y"
    assert service.next_item(Q, LISTED, present={"s2"}, in_flight=set(), state=st)[0]["recipe"] == "c__z"
    st2 = {"stranded": {"s1": "2026-12-01T00:00:00Z"}, "parked": {"c__z": "3" * 64}}
    assert service.next_item(Q, LISTED, present={"s1", "s2"}, in_flight=set(), state=st2) is None


def test_two_inconclusive_runs_park_an_item_until_its_bytes_change():
    st = {"stranded": {}, "parked": {}, "inconclusive": {}}
    service.record(st, Q[0], {"verdict": "inconclusive"}, serial="s1", now="t1")
    assert "a__x" not in st["parked"]
    service.record(st, Q[0], {"verdict": "inconclusive"}, serial="s1", now="t2")
    assert st["parked"]["a__x"] == "1" * 64
    assert service.next_item([{**Q[0], "sha256": "9" * 64}], LISTED, present={"s1"}, in_flight=set(),
                             state=st)[0]["recipe"] == "a__x"          # a new release is a new question


def test_needs_operator_strands_the_board_until_its_canary_boots_again():
    st = {"stranded": {}, "parked": {}, "inconclusive": {}}
    service.record(st, Q[0], {"verdict": "needs_operator"}, serial="s1", now="2026-12-01T00:00:00Z")
    assert st["stranded"] == {"s1": "2026-12-01T00:00:00Z"}
    service.unstrand(st, "s1")
    assert st["stranded"] == {}


def test_the_nudge_says_it_once_per_stranding():
    st = {"stranded": {"s1": "2026-12-01T00:00:00Z"}, "nudged": {}}
    first = nudge.lines(st, LISTED)
    assert len(first) == 1 and "b1" in first[0] and "s1" in first[0]
    assert nudge.lines(st, LISTED) == []
    st["stranded"] = {}
    nudge.lines(st, LISTED)
    st["stranded"] = {"s1": "2026-12-02T00:00:00Z"}
    assert len(nudge.lines(st, LISTED)) == 1                                       # a new stranding, a new nudge


def test_the_watch_line_counts_results_and_stranded_boards(tmp_path):
    d = tmp_path / "docs" / "lab" / "b1"
    for rid, s in (("a__x", "boots"), ("a__y", "broken"), ("a__z", "boots")):
        (d / rid).mkdir(parents=True)
        (d / rid / "result.json").write_text(json.dumps({"status": s}))
    assert status.line(tmp_path, {"stranded": {"s1": "t"}}) == "lab: tested 3, boots 2, broken 1, stranded 1"
    assert status.line(tmp_path, None) == "lab: tested 3, boots 2, broken 1, stranded ?"


# --- no model client anywhere in the lab's loop -----------------------------------------------------------------------
BANNED = {"openai", "anthropic", "groq", "agents", "agno", "litellm", "model_lanes", "groq_enrich", "pr_summary",
          "esp_atlas_core.llm", "llm"}


def _imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("entry", ["jr/lab/run.py", "jr/lab/service.py", "jr/lab/feeder.py", "jr/lab/publish.py",
                                   "jr/lab/nudge.py", "jr/lab/status.py", "scripts/check_lab.py"])
def test_no_module_the_lab_runs_imports_a_model_client(entry):
    sys.path.insert(0, str(REPO / "scripts"))
    import trusted_closure as tc
    mods, _ = tc.closure(REPO, entry)
    files = {entry, *mods}
    hits = {f: sorted(n for n in _imports(REPO / f) if n in BANNED or n.split(".")[0] in BANNED) for f in files}
    assert {f: h for f, h in hits.items() if h} == {}
    assert not {"jr/model_lanes.py", "jr/groq_enrich.py", "apps/core/src/esp_atlas_core/llm.py"} & files


def test_the_daily_watch_line_carries_the_lab_segment(tmp_path, monkeypatch):
    import chores
    state = tmp_path / "lab.json"
    state.write_text(json.dumps({"stranded": {"s1": "t"}}))
    monkeypatch.setenv("JR_LAB_STATE", str(state))
    line = chores.lab_line()
    assert line.startswith("lab: tested ") and line.endswith("stranded 1")


def test_a_stranded_board_is_unstranded_only_when_its_parking_image_really_boots(tmp_path):
    from test_lab import CLEAN, Rig, board_entry
    from lab import run
    boots = run.Lab(board_entry(), effects=Rig(tmp_path, [CLEAN]), out=tmp_path / "o", work=tmp_path / "w", env={})
    assert service.canary_ok(boots) is True
    silent = run.Lab(board_entry(), effects=Rig(tmp_path, [""]), out=tmp_path / "o", work=tmp_path / "w", env={})
    assert service.canary_ok(silent) is False
    gone = run.Lab(board_entry(), effects=Rig(tmp_path, [CLEAN], port_back=False), out=tmp_path / "o",
                   work=tmp_path / "w", env={})
    assert service.canary_ok(gone) is False


# --- #2301 review: a merged result retires its item before the next 05Z feeder run --------------------------------------
def test_an_item_already_done_on_main_is_never_run_again():
    st = {"stranded": {}, "parked": {}}
    done = {("a__x", "1" * 64)}
    pick = service.next_item(Q, LISTED, present={"s1", "s2"}, in_flight=set(), state=st, done=done)
    assert pick[0]["recipe"] == "a__y"
    newer = [{**Q[0], "sha256": "9" * 64}] + Q[1:]                 # new bytes for the same recipe: a new test
    assert service.next_item(newer, LISTED, present={"s1"}, in_flight=set(), state=st, done=done)[0]["recipe"] == "a__x"


def test_done_reads_main_s_results_and_tested_facts(tmp_path):
    """A result.json under docs/lab/ or a recipe whose tested.sha256 equals the bytes: both count, read from the
    freshly pulled clone (the queue on main is only rewritten at 05Z)."""
    from lab import feeder
    rd = tmp_path / "docs" / "lab" / "m5cardputer-adv" / "m5cardputer-adv__unigeek"
    rd.mkdir(parents=True)
    (rd / "result.json").write_text(json.dumps({"recipe": "m5cardputer-adv__unigeek", "sha256": "1" * 64}))
    rec = tmp_path / "data" / "recipes" / "b__y"
    rec.mkdir(parents=True)
    (rec / "recipe.md").write_text("---\nid: b__y\nboard: b\nfirmware: y\ntested:\n  sha256: '" + "2" * 64 + "'\n---\n")
    (tmp_path / "data" / "recipes" / "c__z").mkdir()
    (tmp_path / "data" / "recipes" / "c__z" / "recipe.md").write_text("---\nid: c__z\nboard: c\nfirmware: z\n---\n")
    assert feeder.done_on(tmp_path) == {("m5cardputer-adv__unigeek", "1" * 64), ("b__y", "2" * 64)}


# --- #2338 review: a refused run never blocks the queue behind it, and the loop never retries it every 5 s ------------
def _fresh():
    return {"stranded": {}, "parked": {}, "inconclusive": {}}


def test_a_refused_item_is_parked_and_the_next_item_on_its_board_runs():
    st = _fresh()
    first = service.next_item(Q, LISTED, present={"s1"}, in_flight=set(), state=st)[0]
    service.record(st, first, {"verdict": "refused", "refusal": "item", "reason": "not a merged image for this board"},
                   serial="s1", now="t1")
    assert st["parked"] == {"a__x": "1" * 64} and st["stranded"] == {}
    assert service.next_item(Q, LISTED, present={"s1"}, in_flight=set(), state=st)[0]["recipe"] == "a__y"
    assert service.next_item([{**Q[0], "sha256": "9" * 64}], LISTED, present={"s1"}, in_flight=set(),
                             state=st)[0]["recipe"] == "a__x"          # new bytes are a new question


def test_a_refusal_without_a_named_scope_still_parks_the_item():
    st = _fresh()
    service.record(st, Q[0], {"verdict": "refused", "reason": "x"}, serial="s1", now="t1")
    assert st["parked"] == {"a__x": "1" * 64}


def test_a_failed_download_parks_the_item_only_when_it_fails_twice_on_the_same_bytes():
    st = _fresh()
    service.record(st, Q[0], {"verdict": "refused", "refusal": "fetch"}, serial="s1", now="t1")
    assert st["parked"] == {} and st["inconclusive"] == {f"a__x@{'1' * 64}": 1}
    service.record(st, Q[0], {"verdict": "refused", "refusal": "fetch"}, serial="s1", now="t2")
    assert st["parked"] == {"a__x": "1" * 64}


def test_a_refusal_about_the_board_strands_the_board_not_the_item():
    st = _fresh()
    service.record(st, Q[0], {"verdict": "refused", "refusal": "board", "reason": "no full-flash backup"},
                   serial="s1", now="2026-12-01T00:00:00Z")
    assert st["stranded"] == {"s1": "2026-12-01T00:00:00Z"} and st["parked"] == {}
    assert service.next_item(Q, LISTED, present={"s1"}, in_flight=set(), state=st) is None
    assert service.next_item(Q, LISTED, present={"s1", "s2"}, in_flight=set(), state=st)[0]["recipe"] == "c__z"


def test_a_stranded_board_is_unstranded_only_when_the_lab_could_run_on_it_again(tmp_path):
    from test_lab import CLEAN, URL, MERGED, Rig, board_entry
    from lab import run
    no_backup = run.Lab(board_entry(), effects=Rig(tmp_path, [CLEAN], backup=False), out=tmp_path / "o",
                        work=tmp_path / "w", env={})
    assert service.canary_ok(no_backup) is False
    no_parking = run.Lab(board_entry(), effects=Rig(tmp_path, [CLEAN], serve={URL: MERGED}), out=tmp_path / "o",
                         work=tmp_path / "w", env={})
    assert service.canary_ok(no_parking) is False


@pytest.mark.parametrize("outcome,backoff,expected", [
    ("refused", 60, service.BACKOFF_MIN), ("boots", 60, 5), ("broken", 60, 5), ("inconclusive", 60, 5),
    ("needs_operator", 60, 5), ("idle", 60, service.IDLE_SECONDS), ("off", 60, service.IDLE_SECONDS),
    ("error", 240, 240),
])
def test_the_loop_waits_by_outcome(outcome, backoff, expected):
    assert service.pause(outcome, backoff) == expected


def test_the_nudge_names_why_the_board_stopped_and_unstranding_forgets_it():
    st = _fresh()
    service.record(st, Q[0], {"verdict": "refused", "refusal": "board",
                              "reason": "no full-flash backup with the listed sha256 for this board"},
                   serial="s1", now="2026-12-01T00:00:00Z")
    (line,) = nudge.lines(st, LISTED)
    assert "b1" in line and "no full-flash backup" in line
    service.unstrand(st, "s1")
    assert st["stranded"] == {} and st["stranded_why"] == {}


# --- #2338 review: a published result is never run and published again while its PR waits -----------------------------
def test_a_published_item_is_not_run_again_until_its_bytes_change():
    st = _fresh()
    service.record(st, Q[0], {"verdict": "boots"}, serial="s1", now="t1")
    service.mark_published(st, Q[0])
    assert service.next_item(Q, LISTED, present={"s1"}, in_flight=set(), state=st)[0]["recipe"] == "a__y"
    assert service.next_item([{**Q[0], "sha256": "9" * 64}], LISTED, present={"s1"}, in_flight=set(),
                             state=st)[0]["recipe"] == "a__x"          # a new release is a new question


def test_in_flight_reads_open_lab_prs_from_the_listing_not_the_search_index():
    calls = []
    prs = [{"headRefName": "jr/lab-20261201-1200", "title": "lab: a__x boots at v1.0"},
           {"headRefName": "jr/tick-20261201-1200", "title": "lab: c__z boots at v1.0"},
           {"headRefName": "jr/lab-20261201-1201", "title": "something else"},
           {"headRefName": "feat/x", "title": "feat: lab: thing"}]

    def gh(*a):
        calls.append(a)
        return json.dumps(prs)
    assert service.in_flight_recipes(gh) == {"a__x"}
    (call,) = calls
    assert call[:2] == ("pr", "list") and "--search" not in call
    assert call[call.index("--state") + 1] == "open"
    assert set(call[call.index("--json") + 1].split(",")) == {"headRefName", "title"}
    assert service.in_flight_recipes(lambda *a: "") == set()


def test_one_pass_marks_a_published_result_so_the_next_pass_moves_on(tmp_path, monkeypatch):
    from lab import feeder, run
    (tmp_path / "jr").mkdir()
    board = {"serial": "s1", "board": "b1", "port_by_id": "p1"}
    monkeypatch.setattr(service.lab_boards, "load", lambda p: {"boards": [board]})
    monkeypatch.setattr(service.lab_boards, "chip_name", lambda b: "esp32s3")
    (tmp_path / "docs" / "lab").mkdir(parents=True)
    (tmp_path / "docs" / "lab" / "queue.json").write_text(json.dumps({"items": Q[:2]}))
    serial_dir = tmp_path / "serial"
    serial_dir.mkdir()
    (serial_dir / "p1").write_text("")
    monkeypatch.setattr(service.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(service, "in_flight_recipes", lambda: set())   # the search index has not seen the PR yet
    monkeypatch.setattr(feeder, "done_on", lambda clone: set())
    ran = []

    class FakeLab:
        def __init__(self, b, **k):
            pass

        def run_item(self, item, run_id):
            ran.append(item["recipe"])
            return {"verdict": "boots", "result": {"recipe": item["recipe"]}}
    monkeypatch.setattr(run, "Lab", FakeLab)
    monkeypatch.setattr(run, "RealEffects", lambda env, chip, serial=None: None)
    monkeypatch.setattr(publish, "publish", lambda *a, **k: "https://github.com/o/r/pull/1")
    (tmp_path / "work").mkdir()
    st = _fresh()
    env = {"JR_LAB_SERIAL_DIR": str(serial_dir), "JR_LAB_WORK": str(tmp_path / "work")}
    from datetime import datetime, timezone
    for _ in range(2):
        assert service.one_pass(tmp_path, st, env, now=datetime(2026, 12, 1, 12, tzinfo=timezone.utc)) == "boots"
    assert ran == ["a__x", "a__y"]
    assert st["published"] == {"a__x": "1" * 64, "a__y": "2" * 64}
