"""scripts/check_claims.py, backfill kind (root-cause plan step 2): a board.md change is re-derived by Jr's own
resolver on the PRE-change board, from the trusted checkout; anything the re-derivation does not cover fails."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "jr"), str(REPO / "apps" / "core" / "src")]

import board_backfill as bb  # noqa: E402
import check_claims as cc  # noqa: E402

FIX = REPO / "jr" / "fixtures" / "board_backfill"
TODAY = "2026-11-26"
BID, SOC = "esp32-devkitc", "esp32"
URL = bb.VENDOR_DOC_RESOLVERS["espressif"](BID, SOC)[0]


def _fetch(pages):
    def fetch(url):
        t = pages.get(url)
        return {"ok": True, "status": 200, "text": t} if t is not None else {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


PAGES = {URL: (FIX / "esp32-devkitc.html").read_text()}
BASE = (f"---\nid: {BID}\ntype: board\nbrand: espressif\nname: ESP32-DevKitC\nsoc: {SOC}\n"
        "sources:\n- field: '*'\n  url: https://example.test/devkitc\n  verified: '2026-01-01'\n---\n\n# devkitc\n")


def _head(value="usb-uart-bridge-unspecified", url=URL, extra="", body="# devkitc\n", name="ESP32-DevKitC"):
    return (f"---\nid: {BID}\ntype: board\nbrand: espressif\nname: {name}\nsoc: {SOC}\n{extra}usb_serial: {value}\n"
            "sources:\n- field: '*'\n  url: https://example.test/devkitc\n  verified: '2026-01-01'\n"
            f"- field: usb_serial\n  url: {url}\n  verified: '{TODAY}'\n---\n\n{body}")


def check(head, pages=PAGES):
    return cc.check_board_backfill(BASE, head, REPO / "data", _fetch(pages), TODAY)


def test_a_value_jrs_resolver_re_derives_from_the_cited_page_passes():
    r = check(_head())
    assert r["verdict"] == cc.PASS, r
    assert any("sha256" in x for x in r["reasons"])                     # the source is bound by its hash


@pytest.mark.parametrize("head,why", [
    (_head(value="ch340"), "differs"),                                  # a value the page does not give
    (_head(url="https://example.test/other"), "cited URL"),             # cited somewhere else
    (_head(name="Renamed"), "existing field"),                          # an existing value changed
    (_head(body="# devkitc\nnew prose\n"), "body"),                     # prose changed
    # an editorial field no resolver ever grounds (was `images` until 2026-12-04, when its resolver joined the gate)
    (_head(extra="price_tier: low\n"), "not under the backfill gate"),
])
def test_anything_the_re_derivation_does_not_cover_fails(head, why):
    r = check(head)
    assert r["verdict"] == cc.FAIL and any(why in x for x in r["reasons"]), r


def test_an_unreadable_page_is_inconclusive_never_pass():
    assert check(_head(), pages={})["verdict"] == cc.INCONCLUSIVE


def test_a_board_change_with_no_backfilled_field_is_not_a_backfill_claim():
    assert cc.check_board_backfill(BASE, BASE, REPO / "data", _fetch(PAGES), TODAY) is None


# --- a photo under an existing pinout (2026-12-05) -----------------------------------------------------------------------
# base: the board has `images: {pinout}` and no photo; the head adds only `photo` inside that block with one new
# `field: images` citation. That is the gated addition `images` (re-derived from the cited product page), not a change
# to an existing field; anything else under `images` still fails.
ADA = REPO / "jr" / "fixtures" / "doc_resolvers" / "adafruit"
ADA_URL = "https://www.adafruit.com/product/5300"
ADA_PAGES = {ADA_URL: (ADA / "adafruit-feather-esp32-s2-tft.html").read_text()}
ADA_BASE = (ADA / "adafruit-feather-esp32-s2-tft.board.md").read_text()
PINOUT = ("https://cdn-learn.adafruit.com/assets/assets/000/109/051/medium800/"
          "adafruit_products_Adafruit_ESP32-S2_TFT_Feather_Pinout.png?1645048115")
PHOTO = "https://www.adafruit.com/images/480x360/5300-06.jpg"


def _photo_head(photo=PHOTO, pinout=PINOUT, url=ADA_URL):
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    import yaml
    fm, body = parse_frontmatter_text(ADA_BASE)
    fm["images"] = {**({"pinout": pinout} if pinout else {}), "photo": photo}
    fm["sources"] = fm["sources"] + [{"field": "images", "url": url, "verified": TODAY}]
    return f"---\n{yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip()}\n---\n\n{body.strip()}\n"


def _ada_check(head):
    return cc.check_board_backfill(ADA_BASE, head, REPO / "data", _fetch(ADA_PAGES), TODAY)


def test_a_photo_added_under_an_existing_pinout_and_re_derived_passes():
    r = _ada_check(_photo_head())
    assert r is not None and r["verdict"] == cc.PASS, r


@pytest.mark.parametrize("head,why", [
    (_photo_head(photo="https://www.adafruit.com/images/480x360/9999-01.jpg"), "differs"),   # not the page's photo
    (_photo_head(pinout="https://x/other-pinout.png"), "existing field"),                      # the pinout changed
    (_photo_head(pinout=None), "existing field"),                                              # the pinout removed
    (_photo_head(url="https://example.test/other"), "cited URL"),                               # cited somewhere else
])
def test_anything_but_one_re_derived_photo_under_the_pinout_fails(head, why):
    r = _ada_check(head)
    assert r is not None and r["verdict"] == cc.FAIL and any(why in x for x in r["reasons"]), r
