"""esp_image.validate_merged: the merged flash images the hardware lab writes at 0x0 (jr/lab, 2026-11-30).

A merged image is the bootloader at the chip's offset, ESP-IDF's partition table at 0x8000 and the app at its
partition's offset, with 0xFF between. Every real Cardputer asset measured on 2026-11-30 is one: Launcher
2.8.0/3.0.0 and Bruce 1.17, each with an MD5 entry closing the table, the app at 0x10000, and nothing after it.
`merged_target` means all of it was re-derived from the bytes: the bootloader and the app as intact images for the
board's chip (checksum and SHA-256 recomputed by `validate`), the table's MD5, and the table fitting the board's flash.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

import esp_image

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "esp_image"
MB8 = 8 * 1024 * 1024


def fx(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _review(res, *needles):
    assert res["status"] == esp_image.NEEDS_REVIEW, res
    text = " ".join(res["reasons"]).lower()
    for n in needles:
        assert n.lower() in text, (n, res["reasons"])


@pytest.mark.parametrize("name", ["merged_bootloader_0x0.bin", "merged_s3_md5.bin"])
def test_a_merged_s3_image_is_a_merged_target_with_its_app_offset_and_table_end(name):
    res = esp_image.validate_merged(fx(name), chip="esp32s3", flash_bytes=MB8)
    assert res["status"] == esp_image.MERGED_TARGET and res["chip"] == "esp32s3", res
    assert res["app_offset"] == 0x10000 and res["table_end"] == 0x110000
    assert any("bootloader" in r for r in res["reasons"]) and any("app" in r for r in res["reasons"])


def test_the_board_chip_must_match_or_it_is_refused():
    _review(esp_image.validate_merged(fx("merged_s3_md5.bin"), chip="esp32", flash_bytes=MB8), "esp32s3", "esp32")


def test_an_esp32_merged_image_keeps_its_bootloader_at_0x1000():
    res = esp_image.validate_merged(fx("merged_bootloader_0x1000.bin"), chip="esp32", flash_bytes=MB8)
    assert res["status"] == esp_image.MERGED_TARGET and res["chip"] == "esp32", res


def test_a_table_larger_than_the_boards_flash_is_refused():
    _review(esp_image.validate_merged(fx("merged_s3_md5.bin"), chip="esp32s3", flash_bytes=0x100000),
            "partition table", "flash")


def test_a_wrong_table_md5_is_refused():
    _review(esp_image.validate_merged(fx("merged_s3_bad_md5.bin"), chip="esp32s3", flash_bytes=MB8), "md5")


def test_a_corrupt_app_is_refused():
    _review(esp_image.validate_merged(fx("merged_s3_bad_app.bin"), chip="esp32s3", flash_bytes=MB8),
            "app", "checksum")


def test_bytes_after_the_app_that_are_not_erased_flash_are_refused():
    _review(esp_image.validate_merged(fx("merged_s3_trailing.bin"), chip="esp32s3", flash_bytes=MB8), "after the app")


@pytest.mark.parametrize("name,why", [("app_esp32s3.bin", "partition table"), ("not_esp.bin", "bootloader"),
                                      ("truncated.bin", "bootloader")])
def test_anything_that_is_not_a_merged_image_is_refused(name, why):
    _review(esp_image.validate_merged(fx(name), chip="esp32s3", flash_bytes=MB8), why)


def test_garbage_and_wrong_types_never_raise():
    assert esp_image.validate_merged(b"", chip="esp32s3", flash_bytes=MB8)["status"] == esp_image.NEEDS_REVIEW
    assert esp_image.validate_merged(None, chip="esp32s3", flash_bytes=MB8)["status"] == esp_image.NEEDS_REVIEW
    blob = bytearray(fx("merged_s3_md5.bin"))
    blob[0x8000 + 4] = 0xFF                                      # an app offset past the end of the asset
    assert esp_image.validate_merged(bytes(blob), chip="esp32s3", flash_bytes=MB8)["status"] == esp_image.NEEDS_REVIEW


def test_an_unknown_board_chip_is_refused():
    _review(esp_image.validate_merged(fx("merged_s3_md5.bin"), chip="esp99", flash_bytes=MB8), "esp99")


REAL = os.environ.get("JR_LAB_REAL_ASSETS")                     # a local dir of real release assets (never committed)


@pytest.mark.skipif(not REAL, reason="JR_LAB_REAL_ASSETS not set: the real Cardputer assets stay out of the repo")
@pytest.mark.parametrize("name,app_end_is_asset_end", [("1.17-Bruce-m5stack-cardputer.bin", True),
                                                       ("2.8.0-Launcher-m5stack-cardputer.bin", True),
                                                       ("3.0.0-Launcher-m5stack-cardputer.bin", True)])
def test_the_real_cardputer_assets_are_merged_targets(name, app_end_is_asset_end):
    res = esp_image.validate_merged((Path(REAL) / name).read_bytes(), chip="esp32s3", flash_bytes=MB8)
    assert res["status"] == esp_image.MERGED_TARGET and res["app_offset"] == 0x10000, res


# --- a multi-partition release (Tasmota's factory image, measured 2026-11-30) ----------------------------------------
def test_two_intact_apps_and_data_partitions_are_a_merged_target():
    res = esp_image.validate_merged(fx("merged_esp32_two_apps.bin"), chip="esp32", flash_bytes=MB8)
    assert res["status"] == esp_image.MERGED_TARGET and res["app_offset"] == 0x10000, res
    assert any("2 app" in r for r in res["reasons"])


def test_a_broken_second_app_is_refused():
    _review(esp_image.validate_merged(fx("merged_esp32_bad_second_app.bin"), chip="esp32", flash_bytes=MB8), "app0")


@pytest.mark.parametrize("name", ["merged_esp32_outside_partitions.bin", "merged_esp32_gap_bytes.bin"])
def test_bytes_outside_every_partition_are_refused(name):
    _review(esp_image.validate_merged(fx(name), chip="esp32", flash_bytes=MB8), "outside")


@pytest.mark.skipif(not REAL, reason="JR_LAB_REAL_ASSETS not set")
def test_the_real_tasmota_factory_image_is_a_merged_target():
    res = esp_image.validate_merged((Path(REAL) / "tasmota32.factory-16.0.0.bin").read_bytes(), chip="esp32",
                                    flash_bytes=4 * 1024 * 1024)
    assert res["status"] == esp_image.MERGED_TARGET and res["app_offset"] == 0x10000, res
