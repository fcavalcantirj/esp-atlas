"""Tests for scripts/buy_resolver.py (SPEC-monetization.md §2) — offline, against trimmed copies of the real vendor
pages fetched 2026-11-30 (scripts/fixtures/buy/manifest.json). Any URL the manifest does not list answers 404."""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

import buy_resolver as br

FIX = Path(__file__).resolve().parent / "fixtures" / "buy"
REPO = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((FIX / "manifest.json").read_text())
DATE = "2026-11-30"


class FixtureFetcher:
    def __init__(self, pages=None, extra=None):
        self.pages = dict(pages if pages is not None else MANIFEST["pages"])
        self.extra = extra or {}
        self.calls: list[str] = []

    def fetch(self, url: str) -> br.Page:
        self.calls.append(url)
        if url in self.extra:
            status, ctype, text = self.extra[url]
            return br.Page(url=url, final_url=url, status=status, content_type=ctype, text=text)
        spec = self.pages.get(url)
        if spec is None:
            return br.Page(url=url, final_url=url, status=404, content_type="text/html", text="")
        return br.Page(url=url, final_url=url, status=200, content_type=spec["content_type"],
                       text=(FIX / spec["file"]).read_text(encoding="utf-8"))


def _resolve(board_id: str, fetcher=None):
    rec = MANIFEST["records"][board_id]
    return br.resolve_board(rec, MANIFEST["brands"][rec["brand"]], fetcher or FixtureFetcher(), today=DATE)


# --- the spike, as a test: the five real boards -------------------------------------------------------------------

EXPECTED = {
    "m5stick-s3": ("doc-sku", "https://shop.m5stack.com/products/m5sticks3-esp32s3-mini-iot-dev-kit",
                   {"cited_url": "https://docs.m5stack.com/en/core/StickS3", "sku": "K150"}),
    # the record's '*' source spells it www.lilygo.cc; the entry is the page's own canonical URL
    "lilygo-t-embed": ("cited-product-page", "https://lilygo.cc/products/t-embed",
                       {"cited_url": "https://www.lilygo.cc/products/t-embed"}),
    "xiao-esp32s3": ("doc-table-column", "https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html",
                     {"cited_url": "https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/",
                      "column": "Seeed Studio XIAO ESP32-S3"}),
    "adafruit-feather-esp32-s3": ("cited-product-page", "https://www.adafruit.com/product/5477",
                                  {"cited_url": "https://www.adafruit.com/product/5477"}),
}


@pytest.mark.parametrize("board_id", sorted(EXPECTED))
def test_real_boards_resolve_to_the_spiked_product_page(board_id):
    proof, url, evidence = EXPECTED[board_id]
    result = _resolve(board_id)
    assert result.refusal is None, result.refusal
    assert result.entry == {
        "vendor": MANIFEST["brands"][MANIFEST["records"][board_id]["brand"]]["name"],
        "url": url, "kind": "maker-store", "proof": proof, "evidence": evidence, "verified": DATE,
    }


def test_cardputer_is_refused_because_the_maker_marks_it_eol():
    result = _resolve("m5cardputer")
    assert result.entry is None
    assert result.refusal["reason"] == "eol"
    assert "K132" in result.refusal["detail"]


# --- the proofs' building blocks ----------------------------------------------------------------------------------

def test_title_block_sku_ignores_skus_quoted_further_down_the_page():
    html = (FIX / "m5-docs-stick-s3.html").read_text()
    assert "SKU: U156" in html                      # the incompatible-hat paragraph is in the fixture
    assert br.title_block_skus(html) == ["K150"]


def test_table_column_matches_the_exact_name_only():
    html = (FIX / "seeed-wiki-xiao-esp32s3.html").read_text()
    assert br.column_links(html, "Seeed Studio XIAO ESP32S3") == [
        ("Seeed Studio XIAO ESP32-S3", "https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html")]
    assert br.column_links(html, "Seeed Studio XIAO ESP32S3 Sense") == [
        ("Seeed Studio XIAO ESP32-S3 Sense", "https://www.seeedstudio.com/XIAO-ESP32S3-Sense-p-5639.html")]
    assert br.column_links(html, "XIAO ESP32S3") == [
        ("XIAO ESP32-S3", "https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html")]   # the spec table's own header
    assert br.column_links(html, "Seeed Studio XIAO ESP32C3") == []


def test_product_page_detection_uses_schema_org_product():
    assert br.is_product_page((FIX / "adafruit-product-5477.html").read_text())
    assert br.is_product_page((FIX / "lilygo-t-embed.html").read_text())
    assert not br.is_product_page((FIX / "adafruit-learn-overview.html").read_text())
    assert not br.is_product_page((FIX / "m5-docs-stick-s3.html").read_text())


@pytest.mark.parametrize("url,brand_url,allowed", [
    ("https://shop.m5stack.com/products/x", "https://m5stack.com", True),
    ("https://www.seeedstudio.com/x-p-1.html", "https://www.seeedstudio.com", True),
    ("https://lilygo.cc/products/t-embed", "https://lilygo.cc", True),
    ("https://m5stack.aliexpress.com/store/911661199", "https://m5stack.com", False),
    ("https://www.amazon.com/shops/m5stack", "https://m5stack.com", False),
    ("https://m5stack.com.evil.example/products/x", "https://m5stack.com", False),
    ("http://shop.m5stack.com/products/x", "https://m5stack.com", False),     # https only
    ("https://www.example.co.uk/x", "https://shop.example.co.uk", True),
    ("https://other.co.uk/x", "https://example.co.uk", False),
])
def test_allowed_host_is_the_brand_registrable_domain_over_https(url, brand_url, allowed):
    assert br.allowed(url, brand_url) is allowed


# --- fail closed --------------------------------------------------------------------------------------------------

def test_a_cited_vendor_page_that_does_not_answer_refuses_the_board():
    pages = {u: s for u, s in MANIFEST["pages"].items() if "learn.adafruit.com" not in u or not u.endswith("/pinouts")}
    result = _resolve("adafruit-feather-esp32-s3", FixtureFetcher(pages))
    assert result.entry is None and result.refusal["reason"] == "fetch-failed"


def test_two_different_cited_product_pages_are_ambiguous():
    rec = dict(MANIFEST["records"]["adafruit-feather-esp32-s3"])
    rec["sources"] = rec["sources"] + [{"field": "usb", "url": "https://www.adafruit.com/product/9999"}]
    other = (FIX / "adafruit-product-5477.html").read_text().replace("5477", "9999")
    fetcher = FixtureFetcher(extra={"https://www.adafruit.com/product/9999": (200, "text/html", other)})
    result = br.resolve_board(rec, MANIFEST["brands"]["adafruit"], fetcher, today=DATE)
    assert result.entry is None and result.refusal["reason"] == "ambiguous"


def test_binary_and_foreign_urls_are_never_fetched():
    fetcher = FixtureFetcher()
    _resolve("xiao-esp32s3", fetcher)
    _resolve("adafruit-feather-esp32-s3", fetcher)
    assert not any(u.endswith((".png", ".pdf", ".json")) or ".png?" in u for u in fetcher.calls)
    assert not any("github" in u for u in fetcher.calls)


def test_a_board_with_no_proof_is_refused_not_guessed():
    rec = {"id": "zzz-board", "name": "Nothing Board", "brand": "adafruit", "getting_started": None,
           "sources": [{"field": "*", "url": "https://learn.adafruit.com/adafruit-esp32-s3-feather/overview"}]}
    result = br.resolve_board(rec, MANIFEST["brands"]["adafruit"], FixtureFetcher(), today=DATE)
    assert result.entry is None and result.refusal["reason"] == "no-proof"


# --- the written file ---------------------------------------------------------------------------------------------

def _all_results():
    return {bid: _resolve(bid) for bid in MANIFEST["records"]}


def test_written_file_matches_the_schema_and_is_deterministic(tmp_path):
    out = tmp_path / "buy.json"
    br.write_results(out, _all_results(), replace_all=True)
    first = out.read_bytes()
    br.write_results(out, _all_results(), replace_all=True)
    assert out.read_bytes() == first
    doc = json.loads(first)
    schema = json.loads((REPO / "schema" / "buy.schema.json").read_text())
    jsonschema.validate(doc, schema, format_checker=jsonschema.FormatChecker())
    assert sorted(doc["boards"]) == sorted(EXPECTED)
    assert list(doc["refusals"]) == ["m5cardputer"]


def test_writing_some_boards_keeps_the_others(tmp_path):
    out = tmp_path / "buy.json"
    br.write_results(out, _all_results(), replace_all=True)
    only = {"lilygo-t-embed": _resolve("lilygo-t-embed", FixtureFetcher(pages={}))}   # now fails to fetch
    br.write_results(out, only, replace_all=False)
    doc = json.loads(out.read_text())
    assert "lilygo-t-embed" not in doc["boards"] and doc["refusals"]["lilygo-t-embed"]["reason"] == "fetch-failed"
    assert "xiao-esp32s3" in doc["boards"] and "m5cardputer" in doc["refusals"]


def test_no_output_url_is_a_marketplace_or_a_search():
    for result in _all_results().values():
        if result.entry:
            url = result.entry["url"]
            assert url.startswith("https://") and "/search" not in url and "?" not in url
            assert not any(m in url for m in ("aliexpress", "amazon.", "ebay."))
