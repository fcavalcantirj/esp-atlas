"""jr/conftest.py `frozen_catalog`: the board oracles read the catalog as frozen on 2026-12-16, so a board added to the
live tree never changes their expected sets (2026-12-16: #2883 added DFRobot Romeo ESP32-S3, the board esp-claw's
`dfrobot_romeo_ESP32_S3` names, and 7 oracle tests failed "assert 8 == 7"; the PR may only touch its board and the
demand pair, so it could never fix them)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import board_alias
import board_declared
import board_names
import board_resolver as br

FIX = Path(__file__).resolve().parent / "fixtures"
ROMEO = FIX / "catalog" / "romeo-esp32-s3.board.md"       # the record #2883 adds, as it stood at 8029b8af
TREE = json.loads((FIX / "board_declared" / "esp-claw-tree.json").read_text())


def _esp_claw_refs():
    paths = [t["path"] for t in TREE["tree"] if t["type"] == "blob"]
    return board_declared.manifest_tree_refs(paths)["refs"]


def test_a_board_added_to_the_live_tree_never_moves_the_esp_claw_oracle(tmp_path, monkeypatch, request):
    (tmp_path / "data" / "boards" / "dfrobot" / "romeo-esp32-s3").mkdir(parents=True)
    shutil.copy(ROMEO, tmp_path / "data" / "boards" / "dfrobot" / "romeo-esp32-s3" / "board.md")
    real = board_alias.atlas_boards
    romeo = real(tmp_path)

    def grown(root=None):                                  # the live tree once Romeo merges
        out = dict(real(root))
        if root is None:
            out.update(romeo)
        return out
    monkeypatch.setattr(board_alias, "atlas_boards", grown)
    board_names.clear_caches()
    live = br.resolve_boards(_esp_claw_refs())["resolved"]
    assert live.get("dfrobot_romeo_ESP32_S3") == "romeo-esp32-s3" and len(live) == 8     # what broke #2883's CI

    frozen = request.getfixturevalue("frozen_catalog")       # the oracles' catalog
    assert "romeo-esp32-s3" not in frozen
    assert br.resolve_boards(_esp_claw_refs())["resolved"] == {
        "m5stack_cores3": "m5stack-cores3", "esp32_S3_DevKitC_1": "esp32-s3-devkitc-1",
        "dfrobot_firebeetle_2_ESP32_S3": "firebeetle-2-esp32-s3", "xiao_esp32s3_sense": "xiao-esp32s3-sense",
        "m5stack_sticks3": "m5stick-s3", "lilygo_t_display_s3": "lilygo-t-display-s3",
        "waveshare_ESP32_S3_RLCD_4_2": "waveshare-esp32-s3-rlcd-42"}
