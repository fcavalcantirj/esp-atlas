"""check_claims under producer/checker skew (Jr autonomy slice 4, binding addition of REVIEW-r1, 2026-11-30).

The tick PRODUCES with main's resolvers; check_claims RE-DERIVES with the jr-trusted tag's copy. While the two
closures differ, a FAIL may only mean "main's code changed", so it is INCONCLUSIVE (the PR times out as jr-timeout,
never a veto, and is regenerated after the tag moves), with both closure hashes in the verdict. With the same code
at both, PASS and FAIL stay what they are today."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import check_claims as cc
import trusted_closure as tc

REPO = Path(__file__).resolve().parent.parent
SKEW = {"differ": ["jr/board_backfill.py"], "own": "aaaa1111", "main": "bbbb2222", "files": ["jr/board_backfill.py"]}
CLEAN = {"differ": [], "own": "aaaa1111", "main": "aaaa1111", "files": ["jr/board_backfill.py"]}


def test_skew_turns_a_fail_into_inconclusive_with_both_hashes_and_leaves_pass_and_inconclusive_alone():
    results = [{"id": "a", "verdict": cc.FAIL, "reasons": ["usb_serial differs"]},
               {"id": "b", "verdict": cc.PASS, "reasons": []},
               {"id": "c", "verdict": cc.INCONCLUSIVE, "reasons": ["page unreadable"]}]
    out = cc.apply_skew(results, SKEW)
    assert [r["verdict"] for r in out] == [cc.INCONCLUSIVE, cc.PASS, cc.INCONCLUSIVE]
    assert "aaaa1111" in out[0]["reasons"][-1] and "bbbb2222" in out[0]["reasons"][-1]
    assert "jr/board_backfill.py" in out[0]["reasons"][-1] and "usb_serial differs" in out[0]["reasons"][0]
    assert cc.apply_skew(results, CLEAN) == results and cc.apply_skew(results, None) == results


def _main_tree(tmp_path, edit=None):
    """A copy of main's closure for check_claims; `edit` changes one module the verdict depends on."""
    files = tc.closure(REPO, "scripts/check_claims.py")[0]
    for rel in files:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    if edit:
        (tmp_path / edit).write_text((tmp_path / edit).read_text() + "\n# a resolver fix on main\n")
    (tmp_path / "data").mkdir(exist_ok=True)
    return tmp_path


@pytest.fixture
def one_failing_recipe(monkeypatch, tmp_path):
    rec = tmp_path / "pr" / "recipe.md"
    rec.parent.mkdir(parents=True)
    rec.write_text("---\nid: b__fw\nstatus: build-target\nfirmware: fw\nboard: b\n---\n")
    monkeypatch.setattr(cc, "_targets", lambda all_, base, pr: [rec])
    monkeypatch.setattr(cc, "_catalog", lambda d: ({}, {}))
    monkeypatch.setattr(cc.src, "product_names", lambda d: {})
    monkeypatch.setattr(cc.src, "Http", lambda: None)
    monkeypatch.setattr(cc.src, "PlatformIndex", lambda http: None)
    monkeypatch.setattr(cc, "check_recipe", lambda *a, **k: {"id": "b__fw", "verdict": cc.FAIL, "reasons": ["differs"]})


def test_a_resolver_change_on_main_not_at_the_tag_is_inconclusive_not_fail(one_failing_recipe, tmp_path, capsys):
    main = _main_tree(tmp_path / "main", edit="jr/board_backfill.py")
    code = cc.main(["--all", "--state-root", str(main)])
    out = capsys.readouterr().out
    assert code == 3 and "INCONCLUSIVE" in out and "FAIL " not in out
    assert "jr/board_backfill.py" in out and "closure" in out


def test_the_same_code_at_the_tag_and_main_keeps_today_s_fail(one_failing_recipe, tmp_path, capsys):
    main = _main_tree(tmp_path / "main")
    code = cc.main(["--all", "--state-root", str(main)])
    out = capsys.readouterr().out
    assert code == 1 and "FAIL" in out
    own = tc.closure_hash(tc.closure(REPO, "scripts/check_claims.py")[0], tc.read_dir(REPO))
    assert f"checker closure {own} = main {own}" in out
