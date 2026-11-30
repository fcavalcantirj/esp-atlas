"""jr/build_targets.py — the shadow producer of build-target facts (Jr redesign plan, step 8). No network: the
fact source is faked; the writer and selection are real."""
import json
from pathlib import Path

import pytest
import yaml

import build_targets as bt

SHA = "971c066b37dbe3dbb9ac1096d9e72f32ab5b3452"
CLAIM = {"kind": "pio-env", "repo": {"slug": "o/r", "id": 42}, "sha": SHA, "env": "feather", "board_id": "adafruit_feather_esp32s3_tft",
         "platformio_version": "6.2.0", "platform": {"spec": "x", "package_digest": "a" * 64, "manifest_digest": "b" * 64},
         "files": [{"path": "platformio.ini", "blob": "c" * 40}],
         "sections": [{"name": "env:feather", "file": "platformio.ini", "line": 111}]}


def test_switches_both_default_off():
    assert bt.enabled({}, {}) == (False, "switch off: jr/autonomy.json build_target_shadow is not true")
    assert bt.enabled({"build_target_shadow": True}, {"JR_BUILD_TARGETS": "0"})[0] is False
    assert bt.enabled({"build_target_shadow": True}, {})[0] is True


def test_round_robin_picks_the_next_repos_and_wraps():
    repos = ["a/1", "b/2", "c/3", "d/4"]
    assert bt.pick(repos, cursor="b/2", n=2) == (["c/3", "d/4"], "d/4")
    assert bt.pick(repos, cursor="d/4", n=2) == (["a/1", "b/2"], "b/2")
    assert bt.pick(repos, cursor=None, n=3) == (["a/1", "b/2", "c/3"], "c/3")


def test_a_fact_becomes_a_valid_build_target_recipe(tmp_path):
    rid, text = bt.render("adafruit-feather-esp32-s3-tft", "nightdriverstrip", "esp32-s3", CLAIM, "2026-11-23")
    assert rid == "adafruit-feather-esp32-s3-tft__nightdriverstrip"
    fm = yaml.safe_load(text.split("---")[1])
    assert fm["status"] == "build-target" and fm["claim"] == CLAIM and "flash" not in fm
    assert fm["sources"][0] == {"field": "claim", "url": f"https://github.com/o/r/blob/{SHA}/platformio.ini#L111", "verified": "2026-11-23"}
    from esp_atlas_core.validate import validate_frontmatter
    assert validate_frontmatter(fm, "recipe", ids=None)["errors"] == []
    body = text.split("---", 2)[2]
    assert "Configuration only: not built or tested on hardware." in body and "runs on" not in body


def test_plan_keeps_only_linked_new_pairs_and_caps_them():
    facts = [dict(CLAIM, env=f"e{i}", board_id=f"id{i}") for i in range(14)]
    link = {f"id{i}": f"board-{i}" for i in range(14) if i != 3}                      # id3 links to no board
    existing = {"board-0__fw"}                                                          # an existing pair is never touched
    picked = bt.plan([("fw", "o/r", facts)], link=lambda bid, dig: link.get(bid), existing=existing, cap=10)
    ids = [p[0] for p in picked]
    assert "board-0__fw" not in ids and not any(p[1] == "board-3" for p in picked)
    assert len(ids) == 10 and len(set(ids)) == 10


def test_one_pair_written_once_even_when_two_envs_select_the_same_board():
    facts = [dict(CLAIM, env="a"), dict(CLAIM, env="b")]
    picked = bt.plan([("fw", "o/r", facts)], link=lambda bid, dig: "board-x", existing=set(), cap=10)
    assert [p[0] for p in picked] == ["board-x__fw"] and picked[0][3]["env"] == "a"


def test_a_pair_a_person_removed_is_never_written_back(tmp_path):
    """Real dry run 2026-11-23: the shadow proposed m5stamp-s3__adversary, the recipe the owner removed on
    2026-11-11 (jr/overrides/adversary__edges.json). A person's removal is never overridden by the machine."""
    repo = Path(__file__).resolve().parent.parent
    assert "m5stamp-s3__adversary" in bt.blocked_ids("adversary", repo)
    facts = [dict(CLAIM, board_id="m5stack-stamps3")]
    picked = bt.plan([("adversary", "Isonimus/adversary", facts)], link=lambda bid, dig: "m5stamp-s3",
                     existing=bt.blocked_ids("adversary", repo), cap=10)
    assert picked == []


def test_an_unreadable_override_blocks_the_whole_firmware(tmp_path):
    (tmp_path / "jr" / "overrides").mkdir(parents=True)
    (tmp_path / "jr" / "overrides" / "fw__edges.json").write_text("{not json")
    assert bt.blocked_ids("fw", tmp_path) is None
    assert bt.blocked_ids("other", tmp_path) == set()


class _P:
    def __init__(self, rc, err=""):
        self.returncode, self.stderr, self.stdout = rc, err, ""


# --- one owner (Jr full-autonomy slice 1, 2026-11-29): a -bt PR belongs to jr-data-merge alone -------------------
# Published without an owner, review_routing labelled every -bt PR jr-review too (all 4 ever: #2053 #2074 #2100
# #2127), so the tick canary and the 72 h expiry also claimed it. publish(owner_label=...) labels it jr-data, with
# publish's own REST fallback (jr/test_publish.py), and never routes it to review or arms it.

class _Pub:
    def __init__(self, labelled=True):
        self.calls, self.labelled = [], labelled

    def publish(self, wt, paths, subject, body, **kw):
        self.calls.append(kw)
        return type("R", (), {"pr_url": "https://github.com/o/r/pull/9", "labelled": self.labelled})()


def test_build_target_facts_are_published_owned_by_jr_data_merge_never_routed_to_review():
    pub = _Pub()
    res, failed = bt.publish_facts("wt", ["data/recipes/b__f/recipe.md"], "20261129-0130", pub)
    kw = pub.calls[0]
    assert kw["owner_label"] == "jr-data" and kw["auto_merge"] is False and kw["branch"] == "jr/tick-20261129-0130-bt"
    assert failed is False and res.pr_url


def test_an_owner_label_that_could_not_be_set_fails_the_run():
    _, failed = bt.publish_facts("wt", ["data/recipes/b__f/recipe.md"], "20261129-0130", _Pub(labelled=False))
    assert failed is True


# --- striking distance first (united plan pilot E, 2026-11-26) -------------------------------------------------------

PAGES = [{"page": "/firmware/bruce", "impressions": 480, "clicks": 12, "position": 10.98},
         {"page": "/firmware/top", "impressions": 900, "clicks": 90, "position": 2.1},        # already top: not a target
         {"page": "/firmware/thin", "impressions": 5, "clicks": 0, "position": 9.0},          # too little evidence
         {"page": "/firmware/cathack", "impressions": 156, "clicks": 16, "position": 6.2},
         {"page": "/parts/esp32-c6", "impressions": 500, "clicks": 2, "position": 10.8}]      # not a firmware page


def test_striking_distance_firmware_is_ranked_by_impressions_times_the_position_gap():
    assert bt.striking(PAGES) == ["bruce", "cathack"]


def test_a_run_takes_at_most_two_striking_pages_first_then_the_round_robin():
    repos = ["a\to/a", "bruce\to/bruce", "c\to/c", "cathack\to/cat", "d\to/d"]
    picked, cursor = bt.pick_with_striking(repos, cursor="a\to/a", n=3, striking_ids=["cathack", "bruce", "zzz"])
    assert picked[:2] == ["cathack\to/cat", "bruce\to/bruce"] and len(picked) == 3
    assert picked[2] not in picked[:2] and cursor == picked[2]         # the round robin advances only by its own picks


# --- the product-name refusal (2026-11-27; owner rule of 2026-11-11) -------------------------------------------------

def test_an_env_named_for_another_catalogued_product_never_links_to_a_generic_option():
    import claims_pio_sources as src
    names = src.product_names(Path(__file__).resolve().parent.parent / "data")
    assert src.product_conflict("cardputer", "m5stamp-s3", names) == "m5cardputer"          # the Nov 11 class
    assert src.product_conflict("cardputer", "esp32-s3-devkitc-1", names) == "m5cardputer"
    assert src.product_conflict("esp32-m5atom-lite", "esp32-pico-kit", names) == "m5atom-lite"
    assert src.product_conflict("esp32p4_16MB", "esp32-p4-function-ev-board", names) is None
    assert src.product_conflict("cardputer", "m5cardputer", names) is None                 # its own product
    facts = [dict(CLAIM, env="cardputer", board_id="m5stack-stamps3")]
    picked = bt.plan([("cardputer-ai", "o/r", facts)], link=lambda bid, dig: "m5stamp-s3", existing=set(),
                     conflict=lambda env, board: src.product_conflict(env, board, names))
    assert picked == []


def _stub_main_env(monkeypatch, tmp_path, *, pr_url="https://github.com/o/r/pull/99", label_ok=True):
    import types
    import claims_pio_sources as src
    import publish
    import tools

    monkeypatch.setenv("JR_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("JR_BUILD_TARGETS", raising=False)
    monkeypatch.setattr(bt, "_catalog", lambda _root: ([("fw", "o/r")], {"b1": []}, set()))
    monkeypatch.setattr(bt, "_latest_pages", lambda _root: [])
    monkeypatch.setattr(bt, "blocked_ids", lambda _fid, _root: set())
    monkeypatch.setattr(bt, "facts_for", lambda slug, http, index, wd: [CLAIM])
    monkeypatch.setattr(src, "Http", lambda: object())
    monkeypatch.setattr(src, "PlatformIndex", lambda _h: object())
    monkeypatch.setattr(src, "product_names", lambda _d: {})
    monkeypatch.setattr(src, "board_for", lambda bid, dig, boards: "b1")
    monkeypatch.setattr(src, "product_conflict", lambda env, board, names: None)
    monkeypatch.setattr(tools, "board_soc", lambda board, root: "esp32-s3")

    wt_dir = tmp_path / "wt"
    wt_dir.mkdir(exist_ok=True)
    published_calls = []
    monkeypatch.setattr(publish, "add_worktree", lambda: types.SimpleNamespace(path=wt_dir))
    monkeypatch.setattr(publish, "remove_worktree", lambda _wt: None)

    def fake_publish(wt, paths, title, body, *, branch, auto_merge, owner_label):
        published_calls.append({"paths": paths, "branch": branch, "auto_merge": auto_merge,
                                "owner_label": owner_label})
        reason = f"owned by {owner_label}" + ("" if label_ok else " · label FAILED (denied)")
        return types.SimpleNamespace(pr_url=pr_url, labelled=label_ok, reason=reason)

    monkeypatch.setattr(publish, "publish", fake_publish)
    return published_calls


def test_main_json_switch_off(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("JR_BUILD_TARGETS", "0")
    monkeypatch.setenv("JR_STATE_DIR", str(tmp_path / "state"))
    rc = bt.main(["--publish", "--json"])
    assert rc == 0
    cap = capsys.readouterr()
    doc = json.loads(cap.out)
    assert doc["mode"] == "publish"
    assert doc["status"] == "switch_off"
    assert doc["pr_url"] is None
    assert doc["label"] == bt.LABEL
    assert doc["label_added"] is None
    assert "switch off" in cap.err


def test_main_json_dry_run_with_facts(monkeypatch, tmp_path, capsys):
    calls = _stub_main_env(monkeypatch, tmp_path)
    rc = bt.main(["--json"])
    assert rc == 0
    assert calls == []
    cap = capsys.readouterr()
    doc = json.loads(cap.out)
    assert doc == {
        "mode": "dry-run",
        "status": "noop",
        "reason": "dry-run",
        "repos_checked": 1,
        "facts_count": 1,
        "recipes": ["b1__fw"],
        "pr_url": None,
        "label": bt.LABEL,
        "label_added": None,
    }
    assert "dry run" in cap.err


def test_main_json_publish_ok(monkeypatch, tmp_path, capsys):
    calls = _stub_main_env(monkeypatch, tmp_path, pr_url="https://github.com/o/r/pull/123", label_ok=True)
    monkeypatch.setattr(bt, "enabled", lambda _a, _e: (True, "both switches on"))
    rc = bt.main(["--publish", "--json"])
    assert rc == 0
    assert len(calls) == 1
    assert calls[0]["branch"].startswith("jr/tick-") and calls[0]["branch"].endswith("-bt")
    cap = capsys.readouterr()
    doc = json.loads(cap.out)
    assert doc == {
        "mode": "publish",
        "status": "published",
        "reason": "",
        "repos_checked": 1,
        "facts_count": 1,
        "recipes": ["b1__fw"],
        "pr_url": "https://github.com/o/r/pull/123",
        "label": bt.LABEL,
        "label_added": True,
    }
    assert "published:" in cap.err


def test_main_json_label_failed_exits_one(monkeypatch, tmp_path, capsys):
    _stub_main_env(monkeypatch, tmp_path, pr_url="https://github.com/o/r/pull/124", label_ok=False)
    monkeypatch.setattr(bt, "enabled", lambda _a, _e: (True, "both switches on"))
    rc = bt.main(["--publish", "--json"])
    assert rc == 1
    cap = capsys.readouterr()
    doc = json.loads(cap.out)
    assert doc["status"] == "label_failed"
    assert doc["pr_url"] == "https://github.com/o/r/pull/124"
    assert doc["label_added"] is False
    assert "denied" in doc["reason"]


def test_build_targets_isolated_mode_help():
    import subprocess
    import sys
    p = subprocess.run([sys.executable, "-I", str(bt.REPO / "jr" / "build_targets.py"), "--help"],
                       capture_output=True, text=True)
    assert p.returncode == 0
    assert "--json" in p.stdout
