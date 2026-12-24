"""The board photo resolver (docs/DARK-FACTORY.md build order item 6, COMPLETE lane).

`images` is grounded only by a vendor FIELD source (jr/vendor_extractors), from the one page the board record cites
for the whole record, never from a constructed doc URL. Cite-or-omit: the page must state exactly ONE product image
for the board:
  * m5stack (docs.m5stack.com): the first image of the product gallery that directly follows the page's one <h1>
    (and its SKU line);
  * adafruit / lilygo / sparkfun (the store's product page): the page's og:image, on the vendor's own domain, naming
    an image file, and agreeing with the first image of every schema.org Product the page declares.
Two different images, a foreign host, a guide or accessory page, or an unreachable page: omitted. Only `photo` is
ever grounded (a wrong pinout can fry a board). Fixtures: jr/fixtures/vendor_images/ (SOURCES.md)."""
from __future__ import annotations

import datetime as dt
import importlib
import shutil
import sys
from pathlib import Path

import pytest

import board_backfill
import stage_backfill

REPO = Path(__file__).resolve().parent.parent
FIX = REPO / "jr" / "fixtures" / "vendor_images"
ADA_FIX = REPO / "jr" / "fixtures" / "doc_resolvers" / "adafruit"
TODAY = "2026-12-04"

M5_CORE = "https://docs.m5stack.com/en/core/basic"
M5_CORES3_SE = "https://docs.m5stack.com/en/products/sku/K128-SE"
T_BEAM_SUPREME = "https://lilygo.cc/products/t-beam-supreme"
THING_PLUS_S3 = "https://www.sparkfun.com/sparkfun-thing-plus-esp32-s3.html"
ADA_S2_TFT = "https://www.adafruit.com/product/5300"
ADA_S2_REVERSE_TFT = "https://www.adafruit.com/product/5345"
HELTEC_PAPER = "https://heltec.org/project/wireless-paper/"


def _mod(name: str):
    return importlib.import_module(f"vendor_extractors.{name}")


def _raw(name: str) -> str:
    return (FIX / f"{name}.html").read_text(encoding="utf-8")


# ─── the extractors, on the real pages ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("vendor, page, url, photo", [
    ("m5stack", "m5stack-core", M5_CORE,
     "https://static-cdn.m5stack.com/resource/docs/products/core/basic/basic_01.webp"),
    ("m5stack", "m5stack-cores3-se", M5_CORES3_SE,
     "https://m5stack.oss-cn-shenzhen.aliyuncs.com/resource/docs/products/core/M5CORES3%20SE/4.webp"),
    ("lilygo", "lilygo-t-beam-supreme", T_BEAM_SUPREME,
     "https://lilygo.cc/cdn/shop/files/LILYGO-T-BEAM_10_3bb84be5-da09-4626-8b93-99be997d49b8.jpg"),
    ("sparkfun", "sparkfun-thing-plus-esp32-s3", THING_PLUS_S3,
     "https://www.sparkfun.com/media/catalog/product/W/R/WRL-24408-ESP-32-S3-Feature.jpg"),
])
def test_the_cited_page_states_one_product_photo(vendor, page, url, photo):
    assert _mod(vendor).extract_photo(_raw(page), url) == {"photo": photo}


def test_the_adafruit_product_page_photo_is_its_og_image_where_the_product_agrees():
    raw = (ADA_FIX / "adafruit-feather-esp32-s2-tft.html").read_text(encoding="utf-8")
    assert _mod("adafruit").extract_photo(raw, ADA_S2_TFT) == {"photo": "https://www.adafruit.com/images/480x360/5300-06.jpg"}


def test_the_gallery_photo_is_never_the_pin_map():
    # CoreS3 SE's page also embeds a PinMap image: the photo is the gallery's first image, nothing else is grounded
    out = _mod("m5stack").extract_photo(_raw("m5stack-cores3-se"), M5_CORES3_SE)
    assert set(out) == {"photo"} and "7d8564d8e14a62cbb1f6b8a718ceb9c" not in out["photo"]


def test_an_og_image_that_names_no_image_file_grounds_nothing():
    # adafruit 5345 states og:image ".../480x360/5345-00" with no file type
    assert _mod("adafruit").extract_photo(_raw("adafruit-feather-esp32-s2-reverse-tft"), ADA_S2_REVERSE_TFT) is None


def test_an_og_image_on_a_foreign_host_grounds_nothing():
    # heltec.org's og:image is on static.langshuai.site:6443
    assert _mod("page_image").og_photo(_raw("heltec-wireless-paper"), HELTEC_PAPER, ("heltec.org",)) is None


def test_an_og_image_the_product_does_not_lead_with_grounds_nothing():
    # the same heltec page with its og:image moved onto heltec's own host: its schema.org Product leads with
    # another image (the board in an acrylic case), so the page states two different photos
    raw = _raw("heltec-wireless-paper").replace("static.langshuai.site:6443", "static.heltec.org")
    assert _mod("page_image").og_photo(raw, HELTEC_PAPER, ("heltec.org",)) is None


OWN = ("example.com",)
PAGE = "https://www.example.com/products/board"


def _og(*urls: str, prop: str = "og:image") -> str:
    return "".join(f'<meta property="{prop}" content="{u}">' for u in urls)


def _product(*images) -> str:
    import json
    return "".join('<script type="application/ld+json">' + json.dumps({"@type": "Product", "image": im}) + "</script>"
                   for im in images)


def _group(*variant_images) -> str:
    # lilygo's shape: a ProductGroup naming no image, one Product per radio variant, each with its own photo
    import json
    group = {"@type": "ProductGroup", "hasVariant": [{"@type": "Product", "image": im} for im in variant_images]}
    return '<script type="application/ld+json">' + json.dumps(group) + "</script>"


@pytest.mark.parametrize("raw", [
    "",
    _og("https://www.example.com/a.jpg", "https://www.example.com/b.jpg"),         # two photos: which one?
    _og("https://cdn.other.net/a.jpg"),                                             # a foreign host
    _og("https://example.com.evil.net/a.jpg"),                                      # a lookalike host
    _og("https://notexample.com/a.jpg"),                                            # not a subdomain
    _og("https://www.example.com/image.php?id=5"),                                  # names no image file
    _og("https://www.example.com/a.jpg") + _product(["https://www.example.com/b.jpg"]),           # Product disagrees
    _og("https://www.example.com/a.jpg") + _product("https://www.example.com/a.jpg",
                                                    "https://www.example.com/c.jpg"),              # two products
    _og("https://www.example.com/a.jpg") + _group("https://www.example.com/b.jpg",
                                                  "https://www.example.com/a.jpg"),               # group leads with b
    _og("https://www.example.com/a.jpg") + '<script type="application/ld+json">{"@type": "Product",</script>',  # unreadable
])
def test_anything_but_one_stated_product_image_is_omitted(raw):
    assert _mod("page_image").og_photo(raw, PAGE, OWN) is None


@pytest.mark.parametrize("raw, photo", [
    (_og("http://www.example.com/a.jpg?v=1") + _og("https://www.example.com/a.jpg?v=1", prop="og:image:secure_url"),
     "https://www.example.com/a.jpg"),                                              # one image, two spellings
    (_og("/media/a.png"), "https://www.example.com/media/a.png"),                   # relative: resolved on the page
    (_og("https://cdn.example.com/x/a.jpg") + _product({"@type": "ImageObject", "url": "https://cdn.example.com/y/a.jpg"}),
     "https://cdn.example.com/x/a.jpg"),                                            # Product agrees (same file)
    (_og("https://www.example.com/a.webp?width=265&amp;height=265"), "https://www.example.com/a.webp"),
    (_og("https://www.example.com/a.jpg") + _group("https://www.example.com/a.jpg?w=1920",
                                                   "https://www.example.com/b.jpg"),
     "https://www.example.com/a.jpg"),                                              # variants' own photos: one board
])
def test_one_stated_image_is_the_photo(raw, photo):
    assert _mod("page_image").og_photo(raw, PAGE, OWN) == photo


GALLERY = ('<div class="carousel-container" data-v-1><div class="carousel-preview">'
           '<img src="https://static-cdn.m5stack.com/p/board_01.webp" alt="Preview"></div></div>')


@pytest.mark.parametrize("raw", [
    "",
    '<h1 id="a">A</h1><h1 id="b">B</h1>' + GALLERY,                                  # two products on one page
    '<h1 id="a">A</h1><p>Intro text.</p>' + GALLERY,                                 # the gallery is not the product's
    '<h1 id="a">A</h1>' + GALLERY.replace('alt="Preview"', 'alt="Unit"'),            # its first image is no preview
    '<h1 id="a">A</h1>' + GALLERY.replace("static-cdn.m5stack.com", "cdn.other.net"),  # a foreign host
])
def test_an_m5stack_page_without_its_product_gallery_grounds_nothing(raw):
    assert _mod("m5stack").extract_photo(raw, M5_CORE) is None


def test_the_m5stack_gallery_may_follow_the_sku_line():
    raw = '<h1 id="a">A</h1> <p><span class="product-sku">SKU:K001</span></p>' + GALLERY
    assert _mod("m5stack").extract_photo(raw, M5_CORE) == {"photo": "https://static-cdn.m5stack.com/p/board_01.webp"}


# ─── which page: the one the board itself cites ───────────────────────────────────────────────────

@pytest.mark.parametrize("vendor, fn, page, other", [
    ("m5stack", "doc_page_candidates", M5_CORE, "https://docs.m5stack.com/en/core/fire"),
    ("lilygo", "product_page_candidates", T_BEAM_SUPREME, "https://lilygo.cc/products/t-beam"),
    ("sparkfun", "product_page_candidates", THING_PLUS_S3, "https://www.sparkfun.com/sparkfun-esp32-thing.html"),
])
def test_the_page_is_the_one_the_board_cites_for_the_whole_record(vendor, fn, page, other):
    cands = getattr(_mod(vendor), fn)
    assert cands({"sources": [{"field": "*", "url": page},
                              {"field": "*", "url": "https://github.com/x/y/blob/main/README.md"}]}) == [page]
    assert cands({"sources": [{"field": "*", "url": page}, {"field": "usb_serial", "url": page}]}) == [page]
    assert cands({"sources": [{"field": "display", "url": page}]}) == []          # an accessory's page: never read
    assert cands({"sources": [{"field": "*", "url": page}, {"field": "*", "url": other}]}) == []   # which one? omit
    assert cands({}) == []


# ─── the backfill writes it ───────────────────────────────────────────────────────────────────────

def _board(tmp_path: Path, src: Path, brand: str, board_id: str) -> Path:
    path = tmp_path / "data" / "boards" / brand / board_id / "board.md"
    path.parent.mkdir(parents=True)
    shutil.copy(src, path)
    return path


def _fetch(pages: dict, asked: list | None = None):
    def fetch(url):
        if asked is not None:
            asked.append(url)
        return {"ok": True, "status": 200, "text": pages[url]} if url in pages else \
               {"ok": False, "status": 404, "error": "HTTP 404"}
    return fetch


@pytest.mark.parametrize("brand, board_id, url, photo", [
    ("m5stack", "m5stack-cores3-se", M5_CORES3_SE,
     "https://m5stack.oss-cn-shenzhen.aliyuncs.com/resource/docs/products/core/M5CORES3%20SE/4.webp"),
    ("lilygo", "lilygo-t-beam-supreme", T_BEAM_SUPREME,
     "https://lilygo.cc/cdn/shop/files/LILYGO-T-BEAM_10_3bb84be5-da09-4626-8b93-99be997d49b8.jpg"),
    ("sparkfun", "sparkfun-thing-plus-esp32-s3", THING_PLUS_S3,
     "https://www.sparkfun.com/media/catalog/product/W/R/WRL-24408-ESP-32-S3-Feature.jpg"),
])
def test_backfill_writes_the_photo_cited_to_the_page_it_read(tmp_path, brand, board_id, url, photo):
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    path = _board(tmp_path, FIX / f"{board_id}.board.md", brand, board_id)
    before = path.read_text()
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({url: _raw(board_id)}), TODAY,
                                          fields=("images",))
    assert entry["status"] == "backfilled" and entry["written"] == ["images"]
    assert entry["url"] == url and entry["citations"] == {"images": url}
    fm, _ = board_backfill.parse_frontmatter(path)
    assert fm["images"] == {"photo": photo}
    assert fm["sources"][-1] == {"field": "images", "url": url, "verified": TODAY}
    old, _ = parse_frontmatter_text(before)
    assert old["sources"] == fm["sources"][:-1]                                   # existing citations untouched
    assert {k: v for k, v in fm.items() if k not in ("sources", "images")} == \
        {k: v for k, v in old.items() if k != "sources"}


def test_a_cited_page_without_a_photo_is_a_read_doc_with_nothing_groundable(tmp_path):
    # the product page as served, minus its og:image: the page reads fine and states no photo
    path = _board(tmp_path, FIX / "lilygo-t-beam-supreme.board.md", "lilygo", "lilygo-t-beam-supreme")
    before = path.read_text()
    page = _raw("lilygo-t-beam-supreme").replace('property="og:image', 'property="og:x')
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({T_BEAM_SUPREME: page}), TODAY,
                                          fields=("images",))
    assert entry["status"] == "skipped" and entry["reason"] == "nothing-groundable"
    assert entry["url"] == T_BEAM_SUPREME                     # the cooldown remembers the page it read
    assert path.read_text() == before


def test_an_unreachable_cited_page_is_doc_unreachable(tmp_path):
    # waveshare's cited pages answer 403 ("Just a moment...") to the bot: a fetch failure, never an image-less page
    path = _board(tmp_path, FIX / "lilygo-t-beam-supreme.board.md", "lilygo", "lilygo-t-beam-supreme")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}), TODAY, fields=("images",))
    assert entry["status"] == "skipped" and entry["reason"] == "doc-unreachable"
    assert entry["field_reasons"]["images"]["product_page"] == "doc_unreachable"


def test_an_accessory_page_is_never_read(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: m5-test-board\ntype: board\nbrand: m5stack\nsoc: esp32-s3\n"
                   f"sources:\n- field: display\n  url: {M5_CORE}\n  verified: '2026-09-11'\n---\n\nbody\n")
    path = _board(tmp_path, src, "m5stack", "m5-test-board")
    asked = []
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({M5_CORE: _raw("m5stack-core")}, asked),
                                          TODAY, fields=("images",))
    assert entry["field_reasons"]["images"]["doc_page"] == board_backfill.NO_SOURCE_PAGE
    assert asked == [] and "images" not in board_backfill.parse_frontmatter(path)[0]


def test_one_cited_document_per_board_per_run(tmp_path):
    # the board's Learn guide grounds getting_started this run: its product page waits for a later run, so every
    # field a backfill PR adds for the board cites the one url the trusted gate re-derives
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-metro-esp32-s3\ntype: board\nbrand: adafruit\nsoc: esp32-s3\n"
                   f"sources:\n- field: '*'\n  url: {ADA_S2_TFT}\n  verified: '2026-09-11'\n---\n\nbody\n")
    path = _board(tmp_path, src, "adafruit", "adafruit-metro-esp32-s3")
    guide = board_backfill.VENDOR_DOC_RESOLVERS["adafruit"]("adafruit-metro-esp32-s3", "esp32-s3")[0]
    asked = []
    pages = {guide: "<p>Adafruit Metro ESP32-S3 guide.</p>",
             ADA_S2_TFT: (ADA_FIX / "adafruit-feather-esp32-s2-tft.html").read_text(encoding="utf-8")}
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch(pages, asked), TODAY, write=False,
                                          fields=("getting_started", "images"))
    assert entry["written"] == ["getting_started"] and entry["url"] == guide
    assert ADA_S2_TFT not in asked


def test_size_and_photo_from_one_product_page_cite_that_page(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("---\nid: adafruit-test-feather\ntype: board\nbrand: adafruit\nsoc: esp32-s2\n"
                   f"sources:\n- field: '*'\n  url: {ADA_S2_TFT}\n  verified: '2026-09-11'\n---\n\nbody\n")
    path = _board(tmp_path, src, "adafruit", "adafruit-test-feather")
    asked = []
    page = (ADA_FIX / "adafruit-feather-esp32-s2-tft.html").read_text(encoding="utf-8")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({ADA_S2_TFT: page}, asked), TODAY,
                                          fields=("dimensions_mm", "images"))
    assert entry["written"] == ["images", "dimensions_mm"]
    assert entry["citations"] == {"images": ADA_S2_TFT, "dimensions_mm": ADA_S2_TFT}
    assert asked.count(ADA_S2_TFT) == 1                                           # one read for both fields


def test_the_vendor_doc_page_never_grounds_images(tmp_path):
    # m5stack-core2's doc page (a constructed URL) carries a gallery and a PinMap image; the board cites no page for
    # the whole record, so no images are grounded from it (the old doc-page heuristics wrote photo AND pinout here)
    src = tmp_path / "src.md"
    src.write_text("---\nid: m5stack-core2\ntype: board\nbrand: m5stack\nsoc: esp32\n---\n\nbody\n")
    path = _board(tmp_path, src, "m5stack", "m5stack-core2")
    doc = board_backfill.VENDOR_DOC_RESOLVERS["m5stack"]("m5stack-core2", "esp32")[0]
    page = (REPO / "jr" / "fixtures" / "board_backfill" / "m5stack-core2.html").read_text(encoding="utf-8")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({doc: page}), TODAY, write=False)
    assert "images" not in (entry.get("values") or {})
    # alone on the worklist (no gated field grounded first, so the field source runs): it has no page to read
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({doc: page}), TODAY, write=False,
                                          fields=("images",))
    assert "images" not in (entry.get("values") or {})
    assert entry["field_reasons"]["images"]["doc_page"] == board_backfill.NO_SOURCE_PAGE


@pytest.mark.parametrize("brand, board_id, soc", [
    ("espressif", "esp32-devkitc", "esp32"),
    ("heltec", "heltec-test-board", "esp32-s3"),     # heltec.org's og:image is on a foreign host: no images source
    ("waveshare", "waveshare-test-board", "esp32-s3"),  # waveshare answers the bot 403: no images source
])
def test_other_vendors_never_have_images_on_their_worklist(tmp_path, brand, board_id, soc):
    src = tmp_path / "src.md"
    src.write_text(f"---\nid: {board_id}\ntype: board\nbrand: {brand}\nsoc: {soc}\n"
                   "download_mode: auto\nusb_serial: cp2102n\ngetting_started: https://x\n"
                   "dimensions_mm:\n- 50.0\n- 20.0\n---\n\nbody\n")
    path = _board(tmp_path, src, brand, board_id)
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({}), TODAY)
    assert entry["status"] == "complete"


def test_a_board_with_a_pinout_but_no_photo_gets_the_photo_beside_it(tmp_path):
    # 2026-12-05: the photo goes INTO the existing images block (the pinout untouched); the trusted gate takes a photo
    # added under an existing pinout as the gated addition `images` (scripts/test_check_claims_backfill.py)
    src = (FIX / "m5stack-cores3-se.board.md").read_text().replace(
        "type: board\n", "type: board\nimages:\n  pinout: https://static-cdn.m5stack.com/p/pinmap.png\n")
    p = tmp_path / "src.md"
    p.write_text(src)
    path = _board(tmp_path, p, "m5stack", "m5stack-cores3-se")
    entry = board_backfill.backfill_board(path, tmp_path / "data", _fetch({M5_CORES3_SE: _raw("m5stack-cores3-se")}),
                                          TODAY, fields=("images",))
    assert entry["status"] == "backfilled" and entry["written"] == ["images"]
    assert board_backfill.parse_frontmatter(path)[0]["images"] == {
        "pinout": "https://static-cdn.m5stack.com/p/pinmap.png",
        "photo": "https://m5stack.oss-cn-shenzhen.aliyuncs.com/resource/docs/products/core/M5CORES3%20SE/4.webp"}


def test_a_cooled_board_wakes_on_its_cited_page(tmp_path):
    path = _board(tmp_path, FIX / "lilygo-t-beam-supreme.board.md", "lilygo", "lilygo-t-beam-supreme")
    # every page its field sources would read: its wiki page for download_mode (it has none yet), its cited store page
    # for images
    assert stage_backfill._doc_candidates(path, tmp_path / "data") == [
        "https://wiki.lilygo.cc/products/t-beam-series/t-beam-supreme/", T_BEAM_SUPREME]


# ─── the tick publishes it, and the trusted gate re-derives it ───────────────────────────────────

class _Budget:
    def wrap(self, fn, label):
        return fn

    def remaining_calls(self):
        return 100

    def remaining_seconds(self):
        return 10_000


class _Ctx:
    def __init__(self, root):
        self.root, self.budget, self.dry_run = root, _Budget(), False
        self.now = dt.datetime(2026, 12, 4, 5, 0)


def test_the_stage_publishes_the_photo():
    assert "images" in stage_backfill.PUBLISHED_FIELDS


def test_what_the_stage_publishes_passes_the_trusted_claims_gate(tmp_path):
    sys.path[:0] = [str(REPO / "scripts"), str(REPO / "apps" / "core" / "src")]
    import check_claims
    rel = "data/boards/lilygo/lilygo-t-beam-supreme/board.md"
    _board(tmp_path, FIX / "lilygo-t-beam-supreme.board.md", "lilygo", "lilygo-t-beam-supreme")
    base = (tmp_path / rel).read_text()
    fetch = _fetch({T_BEAM_SUPREME: _raw("lilygo-t-beam-supreme")})
    res = stage_backfill.run(_Ctx(tmp_path), budget=1, fetch=fetch)
    assert res.paths == [rel]
    head = (tmp_path / rel).read_text()
    assert board_backfill.parse_frontmatter(tmp_path / rel)[0]["images"] == {
        "photo": "https://lilygo.cc/cdn/shop/files/LILYGO-T-BEAM_10_3bb84be5-da09-4626-8b93-99be997d49b8.jpg"}
    verdict = check_claims.check_board_backfill(base, head, REPO / "data", fetch, TODAY)
    assert verdict is not None and verdict["verdict"] == check_claims.PASS, verdict


# ─── dfrobot and lolin (2026-12-05; seeed's cited wiki states no product image) ─────────────────────────────────

DFR1117 = "https://wiki.dfrobot.com/dfr1117/"
DFR0654 = "https://wiki.dfrobot.com/dfr0654/"
LOLIN_S3 = "https://www.wemos.cc/en/latest/s3/s3.html"
LOLIN_D32 = "https://www.wemos.cc/en/latest/d32/d32.html"
XIAO_C3 = "https://wiki.seeedstudio.com/XIAO_ESP32C3_Getting_Started/"


@pytest.mark.parametrize("vendor, page, url, photo", [
    ("dfrobot", "dfrobot-beetle-esp32-c6", DFR1117,
     "https://dfimg.dfrobot.com/enshop/image/data/DFR1117/DFR1117-260910%20(1)_1200x630.jpg.webp"),
    ("dfrobot", "dfrobot-firebeetle-2-esp32-e", DFR0654,
     "https://dfimg.dfrobot.com/enshop/DFR0654/DFR0654_Main_01_1200x630.jpg.webp"),
    ("lolin", "lolin-s3", LOLIN_S3, "https://www.wemos.cc/en/latest/_images/s3_v1.0.0_1_16x16.jpg"),
    ("lolin", "lolin-d32", LOLIN_D32, "https://www.wemos.cc/en/latest/_images/d32_v1.0.0_1_16x16.jpg"),
])
def test_dfrobot_and_lolin_cited_pages_state_one_product_photo(vendor, page, url, photo):
    assert _mod(vendor).extract_photo(_raw(page), url) == {"photo": photo}


def test_each_vendor_reads_only_the_one_page_the_record_cites_for_the_whole_record():
    fm = lambda *srcs: {"sources": [{"field": f, "url": u} for f, u in srcs]}
    assert _mod("dfrobot").wiki_page_candidates(fm(("*", DFR1117))) == [DFR1117]
    assert _mod("dfrobot").wiki_page_candidates(fm(("*", DFR1117), ("*", DFR0654))) == []          # two: a guess
    assert _mod("dfrobot").wiki_page_candidates(fm(("usb_serial", DFR1117))) == []                # another field's page
    assert _mod("dfrobot").wiki_page_candidates(fm(("*", "https://www.dfrobot.com/product-2771.html"))) == []
    assert _mod("lolin").doc_page_candidates(fm(("*", LOLIN_S3))) == [LOLIN_S3]
    assert _mod("lolin").doc_page_candidates(fm(("*", "https://www.wemos.cc/en/latest/s3/s3.html#features"))) == []
    assert _mod("lolin").doc_page_candidates(fm(("*", "https://lolin.aliexpress.com/item/1.html"))) == []


def test_dfrobot_and_lolin_are_registered_photo_sources_and_seeed_is_not():
    from vendor_extractors import FIELD_SOURCES
    for vendor in ("dfrobot", "lolin"):
        src = FIELD_SOURCES[vendor]["images"]
        assert src.html and src.extract is _mod(vendor).extract_photo
    assert "images" not in FIELD_SOURCES.get("seeed", {})


def test_seeeds_wiki_states_no_product_image():
    # its og:image is the wiki's site-wide placeholder (wiki-platform/S-tempor.png), written unquoted; the first
    # image under its title carries no mark that it is the product shot. Omitted, never guessed.
    raw = _raw("seeed-xiao-esp32c3")
    assert "wiki-platform/S-tempor.png" in raw
    assert _mod("page_image").og_photo(raw, XIAO_C3, ("seeedstudio.com",)) is None


def test_an_image_url_with_a_space_is_percent_encoded():
    assert _mod("page_image").image_url("https://dfimg.dfrobot.com/a/B (1)_x.jpg.webp", DFR1117, ("dfrobot.com",)) == \
        "https://dfimg.dfrobot.com/a/B%20(1)_x.jpg.webp"


DF_OWN_PAGE = "https://wiki.dfrobot.com/dfr0000/"


@pytest.mark.parametrize("raw", [
    "",
    _og("https://dfimg.dfrobot.com/a.jpg", "https://dfimg.dfrobot.com/b.jpg"),       # two photos
    _og("https://dfimg.dfrobot.com.evil.net/a.jpg"),                                 # lookalike host
    _og("https://img.example.com/a.jpg"),                                            # foreign host
    _og("https://dfimg.dfrobot.com/a"),                                              # no image file
    _og("https://dfimg.dfrobot.com/a.jpg") + _product("https://dfimg.dfrobot.com/b.jpg"),   # Product disagrees
])
def test_dfrobot_anything_but_one_stated_product_image_is_omitted(raw):
    assert _mod("dfrobot").extract_photo(raw, DF_OWN_PAGE) is None


def _lolin(body: str, h1: str = "<h1>S3</h1>") -> str:
    return f"<html><body>{h1}{body}</body></html>"


TOP = '<img alt="TOP_IMG" src="../_images/s3_1.jpg" />'
BOTTOM = '<img alt="BOTTOM_IMG" src="../_images/s3_2.jpg" />'


@pytest.mark.parametrize("raw", [
    "",
    _lolin(BOTTOM + TOP),                                                            # top shot not first
    _lolin(TOP + BOTTOM, h1="<h1>S3</h1><h1>S3 Pro</h1>"),                           # two titles: two products
    _lolin(TOP + BOTTOM + TOP.replace("s3_1", "s3_9")),                              # two top shots
    _lolin('<img alt="TOP_IMG" src="https://cdn.other.net/s3_1.jpg" />'),             # foreign host
    _lolin('<img alt="TOP_IMG" src="../_images/s3_1" />'),                           # no image file
    _lolin('<img src="../_images/s3_1.jpg" />' + BOTTOM),                            # unmarked first image
    TOP + "<h1>S3</h1>",                                                             # the image is not under the title
])
def test_lolin_anything_but_the_one_top_image_under_the_title_is_omitted(raw):
    assert _mod("lolin").extract_photo(raw, LOLIN_S3) is None


def test_lolin_the_top_image_under_the_one_title_is_the_photo():
    assert _mod("lolin").extract_photo(_lolin(TOP + BOTTOM), LOLIN_S3) == {
        "photo": "https://www.wemos.cc/en/latest/_images/s3_1.jpg"}
