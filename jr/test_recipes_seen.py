"""jr/recipes_seen.py — the first-seen date of every recipe, the weekly digest's input (SPEC-monetization.md §7).

The diff rule: append-only. Every recipe directory the file lacks gets the tick's date; an entry already there is never
redated or removed (not even when its recipe is deleted); nothing new means nothing written; a missing or unreadable
file is never recreated by the tick (a fresh file would date the whole catalog "today" and mail it all). The seed reads
main's first-parent history: the UTC date of the commit that added each recipe.md."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

import recipes_seen as rs


def _recipe(root: Path, rid: str) -> None:
    d = root / "data" / "recipes" / rid
    d.mkdir(parents=True, exist_ok=True)
    (d / "recipe.md").write_text(f"---\nid: {rid}\ntype: recipe\n---\n", encoding="utf-8")


def _seen(root: Path, recipes: dict) -> Path:
    p = root / rs.RELPATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": 1, "recipes": recipes}), encoding="utf-8")
    return p


def test_new_recipes_get_today_and_old_entries_never_change(tmp_path):
    for rid in ("a__x", "b__y", "c__z"):
        _recipe(tmp_path, rid)
    _seen(tmp_path, {"a__x": "2026-10-01", "gone__w": "2026-09-01"})      # gone__w: its recipe was deleted
    assert rs.update(tmp_path, "2026-12-01") == rs.RELPATH
    doc = json.loads((tmp_path / rs.RELPATH).read_text())
    assert doc["recipes"] == {"a__x": "2026-10-01", "b__y": "2026-12-01", "c__z": "2026-12-01", "gone__w": "2026-09-01"}
    assert list(doc["recipes"]) == sorted(doc["recipes"])                  # deterministic bytes


def test_nothing_new_writes_nothing(tmp_path):
    _recipe(tmp_path, "a__x")
    p = _seen(tmp_path, {"a__x": "2026-10-01"})
    before = p.read_bytes()
    assert rs.update(tmp_path, "2026-12-01") is None
    assert p.read_bytes() == before


def test_the_same_day_twice_is_byte_identical(tmp_path):
    _recipe(tmp_path, "a__x")
    _seen(tmp_path, {})
    rs.update(tmp_path, "2026-12-01")
    first = (tmp_path / rs.RELPATH).read_bytes()
    assert rs.update(tmp_path, "2026-12-01") is None
    assert (tmp_path / rs.RELPATH).read_bytes() == first


@pytest.mark.parametrize("content", [None, "not json", '{"version": 2, "recipes": {}}', '{"version": 1, "recipes": []}',
                                     '{"version": 1, "recipes": {"a__x": "yesterday"}}'])
def test_a_missing_or_unreadable_file_is_never_recreated(tmp_path, content):
    _recipe(tmp_path, "a__x")
    p = tmp_path / rs.RELPATH
    if content is not None:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    with pytest.raises(rs.SeenError):
        rs.update(tmp_path, "2026-12-01")
    assert (p.read_text() if content is not None else None) == content


def _git(repo: Path, *args: str, when: str | None = None) -> None:
    env = {**os.environ, "GIT_AUTHOR_DATE": when or "", "GIT_COMMITTER_DATE": when or ""} if when else None
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True, env=env)


def test_the_seed_is_the_utc_date_main_first_added_each_recipe(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@t.t")
    _git(repo, "config", "user.name", "t")
    _recipe(repo, "a__x")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "a", when="2026-10-01T23:30:00-03:00")        # 2026-10-02 in UTC
    _git(repo, "checkout", "-qb", "feature")
    _recipe(repo, "b__y")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "b on a branch", when="2026-10-05T12:00:00Z")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "feature", "-m", "merge b", when="2026-10-09T12:00:00Z")   # main got it here
    (repo / "data" / "recipes" / "a__x" / "recipe.md").write_text("---\nid: a__x\nstatus: reported\n---\n")
    _git(repo, "commit", "-qam", "edit a", when="2026-11-01T12:00:00Z")                         # an edit never redates
    assert rs.seed_from_git(repo) == {"a__x": "2026-10-02", "b__y": "2026-10-09"}


def test_the_seed_refuses_a_shallow_clone(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / ".git" / "shallow").write_text("0" * 40 + "\n")
    with pytest.raises(rs.SeenError):
        rs.seed_from_git(repo)


def test_the_committed_file_is_valid():
    """The committed file loads (a recipe merged since the last tick is simply not in it yet: the next tick adds it)."""
    doc = rs.load(Path(__file__).resolve().parent.parent)
    assert doc and all(rs.DATE.match(d) for d in doc.values())
