"""GET /buy/{board_id} (SPEC-monetization.md §2): the board's where-to-buy entries, [] when none. It reads only
data/buy.json (esp_atlas_core.buy), never the index."""
import json

import pytest

from esp_atlas_core import buy

ENTRY = {"vendor": "Seeed Studio", "url": "https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html", "kind": "maker-store",
         "proof": "doc-table-column", "verified": "2026-11-30",
         "evidence": {"cited_url": "https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/",
                      "column": "Seeed Studio XIAO ESP32-S3"}}


@pytest.fixture
def buy_dir(tmp_path, monkeypatch):
    (tmp_path / buy.BUY_FILE).write_text(json.dumps({"version": 1, "boards": {"xiao-esp32s3": [ENTRY]}, "refusals": {}}))
    monkeypatch.setattr(buy, "DATA_DIR", tmp_path)
    return tmp_path


def test_buy_entries_for_a_board(client, buy_dir):
    r = client.get("/buy/xiao-esp32s3")
    assert r.status_code == 200
    assert r.json() == {"board": "xiao-esp32s3", "entries": [ENTRY]}


def test_a_board_without_entries_answers_an_empty_list(client, buy_dir):
    r = client.get("/buy/m5cardputer")
    assert r.status_code == 200 and r.json() == {"board": "m5cardputer", "entries": []}


def test_a_malformed_file_answers_an_empty_list(client, buy_dir):
    (buy_dir / buy.BUY_FILE).write_text("{nope")
    r = client.get("/buy/xiao-esp32s3")
    assert r.status_code == 200 and r.json()["entries"] == []


def test_a_non_slug_id_is_refused(client, buy_dir):
    assert client.get("/buy/Xiao%20ESP32").status_code == 422
