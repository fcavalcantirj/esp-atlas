"""scripts/validate.py's data/buy.json gate (SPEC-monetization.md §2): the CI validate job refuses a buy list that
names a ghost board, leaves the brand's own domain, or fails its schema. A missing file is fine."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import validate

REPO = Path(__file__).resolve().parent.parent
ENTRY = {"vendor": "Seeed Studio", "url": "https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html", "kind": "maker-store",
         "proof": "doc-table-column", "verified": "2026-11-30",
         "evidence": {"cited_url": "https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/"}}


def _tree(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    (data / "boards" / "seeed").mkdir(parents=True)
    shutil.copytree(REPO / "data" / "boards" / "seeed" / "xiao-esp32s3", data / "boards" / "seeed" / "xiao-esp32s3")
    shutil.copytree(REPO / "data" / "brands" / "seeed", data / "brands" / "seeed")
    return data


def test_no_buy_file_is_valid(tmp_path):
    assert validate.check_buy(_tree(tmp_path)) == []


def test_a_resolver_shaped_file_is_valid(tmp_path):
    data = _tree(tmp_path)
    (data / "buy.json").write_text(json.dumps({"version": 1, "boards": {"xiao-esp32s3": [ENTRY]}, "refusals": {}}))
    assert validate.check_buy(data) == []


def test_a_ghost_board_or_foreign_host_fails(tmp_path):
    data = _tree(tmp_path)
    bad = dict(ENTRY, url="https://www.amazon.com/dp/B0000000")
    (data / "buy.json").write_text(json.dumps({"version": 1, "boards": {"xiao-esp32s3": [bad], "ghost": [ENTRY]},
                                               "refusals": {}}))
    errors = validate.check_buy(data)
    assert any("ghost" in e for e in errors) and any("amazon" in e for e in errors)
    assert all(e.startswith("data/buy.json") for e in errors)


def test_unreadable_json_fails(tmp_path):
    data = _tree(tmp_path)
    (data / "buy.json").write_text("{nope")
    assert validate.check_buy(data) and validate.check_buy(data)[0].startswith("data/buy.json")
