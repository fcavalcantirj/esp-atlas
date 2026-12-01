"""esp_atlas_core.buy (SPEC-monetization.md §1–§2): the where-to-buy list is served, validated, and never read by the
index, search or ranking."""
import json
import shutil
import sqlite3

import pytest

from esp_atlas_core import buy
from esp_atlas_core.frontmatter import iter_data_files
from esp_atlas_core.index_build import build_index
from esp_atlas_core.paths import DATA_DIR

ENTRY = {
    "vendor": "Seeed Studio", "url": "https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html", "kind": "maker-store",
    "proof": "doc-table-column", "verified": "2026-11-30",
    "evidence": {"cited_url": "https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/",
                 "column": "Seeed Studio XIAO ESP32-S3"},
}
DOC = {"version": 1, "boards": {"xiao-esp32s3": [ENTRY]},
       "refusals": {"m5cardputer": {"reason": "eol", "detail": "K132", "checked": "2026-11-30"}}}
BOARDS = {"xiao-esp32s3": "seeed", "m5cardputer": "m5stack"}
BRAND_URLS = {"seeed": "https://www.seeedstudio.com", "m5stack": "https://m5stack.com"}


def _write(tmp_path, doc):
    (tmp_path / buy.BUY_FILE).write_text(json.dumps(doc) if not isinstance(doc, str) else doc, encoding="utf-8")
    return tmp_path


def test_entries_for_a_board(tmp_path):
    assert buy.entries_for("xiao-esp32s3", data_dir=_write(tmp_path, DOC)) == [ENTRY]


@pytest.mark.parametrize("doc", [None, "{not json", {"version": 2, "boards": {}, "refusals": {}},
                                 {"version": 1, "boards": {"xiao-esp32s3": [{"url": "javascript:alert(1)"}]},
                                  "refusals": {}}])
def test_a_missing_or_malformed_file_serves_no_links_and_never_raises(tmp_path, doc):
    data_dir = tmp_path if doc is None else _write(tmp_path, doc)
    assert buy.entries_for("xiao-esp32s3", data_dir=data_dir) == []


def test_an_unknown_board_has_no_links(tmp_path):
    assert buy.entries_for("no-such-board", data_dir=_write(tmp_path, DOC)) == []


def test_validate_accepts_the_resolver_shape():
    assert buy.validate(DOC, BOARDS, BRAND_URLS) == []


@pytest.mark.parametrize("mutate,needle", [
    (lambda d: d["boards"].update({"ghost-board": [dict(ENTRY)]}), "ghost-board"),
    (lambda d: d["boards"]["xiao-esp32s3"][0].update({"url": "https://www.aliexpress.com/item/1.html"}), "brand"),
    (lambda d: d["boards"]["xiao-esp32s3"][0].update({"url": "http://www.seeedstudio.com/x-p-1.html"}), "https"),
    (lambda d: d["boards"]["xiao-esp32s3"][0].update({"affiliate_tag": "x"}), "affiliate_tag"),
    (lambda d: d["refusals"].update({"xiao-esp32s3": {"reason": "eol", "checked": "2026-11-30"}}), "both"),
])
def test_validate_refuses(mutate, needle):
    doc = json.loads(json.dumps(DOC))
    mutate(doc)
    errors = buy.validate(doc, BOARDS, BRAND_URLS)
    assert errors and any(needle in e for e in errors), errors


def test_the_catalog_loader_never_yields_the_buy_file(tmp_path):
    (tmp_path / "boards" / "seeed" / "xiao-esp32s3").mkdir(parents=True)
    shutil.copy(DATA_DIR / "boards" / "seeed" / "xiao-esp32s3" / "board.md",
                tmp_path / "boards" / "seeed" / "xiao-esp32s3" / "board.md")
    _write(tmp_path, DOC)
    assert [p.name for _k, p in iter_data_files(tmp_path)] == ["board.md"]


def _rows(db_path):
    conn = sqlite3.connect(db_path)
    try:
        parts = conn.execute("SELECT * FROM parts ORDER BY id").fetchall()
        fts = conn.execute("SELECT * FROM parts_fts ORDER BY rowid").fetchall()
        return parts, fts
    finally:
        conn.close()


def test_the_index_is_identical_with_and_without_the_buy_file(tmp_path, monkeypatch):
    """Constraint 1: the ranking/search inputs (the whole parts + FTS index) do not change when buy.json changes."""
    from esp_atlas_core import index_build

    without, with_buy = tmp_path / "a", tmp_path / "b"
    shutil.copytree(DATA_DIR, without / "data", ignore=shutil.ignore_patterns(buy.BUY_FILE))
    shutil.copytree(without / "data", with_buy / "data")
    _write(with_buy / "data", DOC)
    # _row_for stores each record's path relative to REPO_ROOT (see test_facets.py): point it at each tree in turn.
    monkeypatch.setattr(index_build, "REPO_ROOT", without)
    build_index(db_path=tmp_path / "a.db", data_dir=without / "data")
    monkeypatch.setattr(index_build, "REPO_ROOT", with_buy)
    build_index(db_path=tmp_path / "b.db", data_dir=with_buy / "data")
    parts_a, fts_a = _rows(tmp_path / "a.db")
    assert parts_a and fts_a
    assert (parts_a, fts_a) == _rows(tmp_path / "b.db")
