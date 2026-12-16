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


# --- a field the tag's code omits, re-derived by main's code (2026-12-12) -----------------------------------------------
# The owner: "ALL MUST BE AUTONOMOUS". The tag a person moves holds every vendor extractor, so a NEW extractor's values
# failed here until the tag moved (Adafruit dimensions: extractor merged Dec 7, values on main Dec 10). A field the tag's
# re-derivation omits is re-derived by main's code (machine-reviewed, run in a child with no credentials); where the
# tag's code derives a value it stays the authority.
DIMS_URL = "https://example.test/product"


def _dims_head(dims="[85.0, 56.0, 10.8]", url=DIMS_URL):
    return (f"---\nid: {BID}\ntype: board\nbrand: espressif\nname: ESP32-DevKitC\nsoc: {SOC}\ndimensions_mm: {dims}\n"
            "sources:\n- field: '*'\n  url: https://example.test/devkitc\n  verified: '2026-01-01'\n"
            f"- field: dimensions_mm\n  url: {url}\n  verified: '{TODAY}'\n---\n\n# devkitc\n")


def _main(values, url=DIMS_URL, status="backfilled"):
    calls = []

    def rederive(base_text):
        calls.append(base_text)
        return {"values": values, "url": url, "status": status}
    rederive.calls = calls
    return rederive


def test_a_field_the_tags_code_omits_passes_on_mains_re_derivation():
    main = _main({"dimensions_mm": [85.0, 56.0, 10.8]})
    r = cc.check_board_backfill(BASE, _dims_head(), REPO / "data", _fetch(PAGES), TODAY, rederive_main=main)
    assert r["verdict"] == cc.PASS, r
    assert main.calls == [BASE]                                         # main re-derives the PRE-change board
    assert any("main's code" in x and "dimensions_mm" in x for x in r["reasons"])


def test_without_mains_re_derivation_a_field_the_tag_omits_still_fails():
    r = cc.check_board_backfill(BASE, _dims_head(), REPO / "data", _fetch(PAGES), TODAY)
    assert r["verdict"] == cc.FAIL and any("omits it" in x for x in r["reasons"]), r


@pytest.mark.parametrize("main,why", [
    (_main({"dimensions_mm": [80.0, 56.0, 10.8]}), "differs"),          # main derives another value
    (_main({"dimensions_mm": [85.0, 56.0, 10.8]}, url="https://example.test/other"), "cited URL"),
    (_main({}), "omits it"),                                            # main omits it too
    (_main({}, status="skipped"), "omits it"),
])
def test_mains_re_derivation_must_match_the_recorded_value_and_citation(main, why):
    r = cc.check_board_backfill(BASE, _dims_head(), REPO / "data", _fetch(PAGES), TODAY, rederive_main=main)
    assert r["verdict"] == cc.FAIL and any(why in x for x in r["reasons"]), r


def test_where_the_tags_code_derives_a_value_main_never_overrides_it():
    """usb_serial: the tag re-derives usb-uart-bridge-unspecified from the page; a recorded ch340 fails even when main's
    code (a changed extractor) says ch340. Main is never asked about a field the tag covers."""
    main = _main({"usb_serial": "ch340"}, url=URL)
    r = cc.check_board_backfill(BASE, _head(value="ch340"), REPO / "data", _fetch(PAGES), TODAY, rederive_main=main)
    assert r["verdict"] == cc.FAIL and any("differs" in x for x in r["reasons"]), r
    assert main.calls == []


def test_a_page_the_tag_cannot_read_is_judged_by_main_or_stays_inconclusive():
    main = _main({"dimensions_mm": [85.0, 56.0, 10.8]})
    r = cc.check_board_backfill(BASE, _dims_head(), REPO / "data", _fetch({}), TODAY, rederive_main=main)
    assert r["verdict"] == cc.PASS, r
    r = cc.check_board_backfill(BASE, _dims_head(), REPO / "data", _fetch({}), TODAY, rederive_main=lambda b: None)
    assert r["verdict"] == cc.INCONCLUSIVE, r


def test_the_child_runs_mains_resolver_isolated_and_without_credentials(tmp_path, monkeypatch):
    """main_rederiver: main's jr/board_backfill.backfill_board(write=False) on the pre-change board, in a `python -I` child
    whose environment carries no token; its JSON line is the entry. A child that fails or prints no JSON is None."""
    root = tmp_path / "main"
    (root / "jr").mkdir(parents=True)
    (root / "jr" / "board_backfill.py").write_text(
        "import os, json\n"
        "def default_fetch(url):\n    return {'ok': False}\n"
        "def backfill_board(path, data_root, fetch, today, write=True):\n"
        "    assert write is False and path.read_text().startswith('---') and today == '" + TODAY + "'\n"
        "    leaked = sorted(k for k in os.environ if 'TOKEN' in k or 'KEY' in k)\n"
        "    return {'values': {'dimensions_mm': [1.0, 2.0, 3.0]}, 'url': 'u', 'status': 'backfilled', 'leaked': leaked}\n")
    monkeypatch.setenv("GH_TOKEN", "secret-value")
    monkeypatch.setenv("OPENAI_API_KEY", "secret-value")
    e = cc.main_rederiver(root, REPO / "data", TODAY)(BASE)
    assert e == {"values": {"dimensions_mm": [1.0, 2.0, 3.0]}, "url": "u", "status": "backfilled", "leaked": []}
    (root / "jr" / "board_backfill.py").write_text("raise SystemExit(3)\n")
    assert cc.main_rederiver(root, REPO / "data", TODAY)(BASE) is None


def test_a_relative_state_root_reaches_mains_checkout_from_the_childs_temp_dir(tmp_path, monkeypatch):
    """CI passes `--state-root main` (validate.yml claims job), relative to the job's workspace. The child runs in a
    throwaway directory, so the paths it is handed must already be absolute (#2749 review, 2026-12-12)."""
    root = tmp_path / "main"
    (root / "jr").mkdir(parents=True)
    (root / "data").mkdir()
    (root / "jr" / "board_backfill.py").write_text(
        "def default_fetch(url):\n    return {'ok': False}\n"
        "def backfill_board(path, data_root, fetch, today, write=True):\n"
        "    return {'values': {'x': data_root.is_dir()}, 'url': 'u', 'status': 'backfilled'}\n")
    monkeypatch.chdir(tmp_path)
    e = cc.main_rederiver(Path("main"), Path("main/data"), TODAY)(BASE)
    assert e == {"values": {"x": True}, "url": "u", "status": "backfilled"}


# --- platformio_definitions: re-derived by the linker (jr/platformio_link.py) on MAIN's catalog (2026-12-16) ----------
# Measured 2026-12-16: the linker (R1/R2 evidence) links 57 boards, 21 of which have no definitions because nothing ran
# it; 11 of those 21 have no firmware recipe, and a build-target fact reaches a board only through its definitions.
import platformio_link as pl  # noqa: E402

PIO_PAGE = "https://heltec.org/project/wifi-kit-32-v3/"
PIO_ID, PIO_BID = "heltec_wifi_kit_32_V3", "heltec-wifi-kit-32-v3"
PIO_MAN = {PIO_ID: {lin: {"url": "http://www.heltec.org/project/wifi-kit-32-v3", "mcu": "esp32s3",
                          "digest": ("a" if lin == "official" else "b") * 64} for lin in ("official", "pioarduino")}}
PIO_BASE = (f"---\nid: {PIO_BID}\ntype: board\nbrand: heltec\nname: WiFi Kit 32 V3\nsoc: esp32-s3\n"
            f"sources:\n- field: '*'\n  url: {PIO_PAGE}\n  verified: '2026-09-01'\n---\n\nBody.\n")


def _pio_main(tmp_path, base=PIO_BASE):
    d = tmp_path / "data" / "boards" / "heltec" / PIO_BID
    d.mkdir(parents=True)
    (d / "board.md").write_text(base, encoding="utf-8")
    return tmp_path / "data"


def _pio_head(tmp_path, entries=None, urls=None, base=PIO_BASE):
    p = tmp_path / "head.md"
    p.write_text(base, encoding="utf-8")
    e, u = pl.entries_for([PIO_ID], PIO_MAN)
    pl.write_definitions(p, entries if entries is not None else e, urls if urls is not None else u, TODAY)
    return p.read_text(encoding="utf-8")


def pio_check(tmp_path, head, main_base=PIO_BASE, manifests=PIO_MAN, pages=None):
    return cc.check_board_backfill(PIO_BASE, head, _pio_main(tmp_path, main_base), _fetch(pages or {}), TODAY,
                                   manifests=manifests)


def test_the_field_is_under_the_gate():
    assert "platformio_definitions" in cc.BACKFILL_FIELDS


def test_definitions_the_linker_re_derives_on_mains_catalog_pass_without_any_vendor_page(tmp_path):
    r = pio_check(tmp_path, _pio_head(tmp_path))
    assert r["verdict"] == cc.PASS and r["fields"] == ["platformio_definitions"], r


def test_definitions_the_linker_does_not_re_derive_fail(tmp_path):
    e, u = pl.entries_for([PIO_ID], PIO_MAN)
    wrong = [dict(e[0], manifest_digest="c" * 64), e[1]]
    cases = [("a", wrong, None, "differs"), ("b", e[:1], u[:1], "differs"), ("c", None, [u[1], u[0]], "cited"),
             ("d", None, u + ["https://example.test/x"], "citations added")]
    for sub, entries, urls, why in cases:
        d = tmp_path / f"case-{sub}"
        d.mkdir()
        r = pio_check(d, _pio_head(d, entries=entries, urls=urls))
        assert r["verdict"] == cc.FAIL and any(why in x for x in r["reasons"]), (sub, r)


def test_evidence_only_the_pr_brings_never_links(tmp_path):
    """The product page that makes R2 match is in the PR's head, not in main's record: main's catalog decides."""
    bare = PIO_BASE.replace(PIO_PAGE, "https://example.test/other")
    head = _pio_head(tmp_path, base=PIO_BASE)
    r = cc.check_board_backfill(bare, head, _pio_main(tmp_path / "m", bare), _fetch({}), TODAY, manifests=PIO_MAN)
    assert r["verdict"] == cc.FAIL and any("omits" in x for x in r["reasons"]), r


def test_unreadable_manifests_are_inconclusive_never_pass(tmp_path, monkeypatch):
    def down(get=None):
        raise pl.Unreadable("codeload: HTTP 503")
    monkeypatch.setattr(pl, "fetch_cached", down)
    r = cc.check_board_backfill(PIO_BASE, _pio_head(tmp_path), _pio_main(tmp_path / "m"), _fetch({}), TODAY)
    assert r["verdict"] == cc.INCONCLUSIVE and any("503" in x for x in r["reasons"]), r


def test_definitions_beside_a_vendor_field_are_each_re_derived(tmp_path):
    head = _pio_head(tmp_path).replace("sources:", "usb_serial: usb-uart-bridge-unspecified\nsources:", 1)
    head = head.replace("\n---\n\nBody.", f"\n- field: usb_serial\n  url: https://example.test/none\n  verified: '{TODAY}'\n---\n\nBody.", 1)
    r = pio_check(tmp_path, head)
    assert sorted(r["fields"]) == ["platformio_definitions", "usb_serial"]
    assert r["verdict"] != cc.PASS                          # the vendor field has no resolver here: never waved through
