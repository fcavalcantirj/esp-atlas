"""A recipe's `tested` (the hardware lab's cited fact) survives the API, so the page can show "REAL TESTED BY ATLAS JR"
for exactly that version (docs/handovers/2026-11-30-jr-hardware-lab, S4). Recipes without it serialize null."""
from esp_atlas_api.models import RecipeRecord

BASE = {"id": "b__f", "type": "recipe", "board": "b", "firmware": "f", "chip_family": "esp32-s3", "status": "unverified",
        "sources": [{"field": "*", "url": "https://github.com/o/r", "verified": "2026-11-20"}]}
TESTED = {"status": "boots", "via": "lab", "as_of": "2026-12-01", "version": "1.9.0",
          "asset_url": "https://github.com/o/r/releases/download/1.9.0/fw.bin", "sha256": "3" * 64, "offset": "0x0",
          "board_serial": "70:AF:09:DF:B4:FC",
          "log_url": "https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/" + "a" * 40 + "/docs/lab/b/b__f/r.log",
          "capture_seconds": 30, "resets": 1}


def test_tested_survives_the_response_model():
    r = RecipeRecord(**BASE, tested=TESTED).model_dump()
    assert r["tested"] == {**TESTED, "installed_with": None}       # a merged result names no parking image


def test_a_composed_results_installed_with_survives_the_response_model():
    """SPEC-coverage-verification.md, amendment 2026-12-14: a Launcher app tested inside the parking image. Dropped,
    the site would show a composed `boots` with no word of the Launcher."""
    iw = {"url": "https://github.com/bmorcelli/Launcher/releases/download/2.8.0/Launcher-m5stack-cardputer.bin",
          "sha256": "4" * 64}
    composed = {**TESTED, "offset": "0x10000", "installed_with": iw}
    assert RecipeRecord(**BASE, tested=composed).model_dump()["tested"] == composed


def test_a_recipe_without_tested_serializes_null():
    assert RecipeRecord(**BASE).model_dump()["tested"] is None
