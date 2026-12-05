# SPEC — Per-vendor board image grounding (photo + pinout diagram)

> **Images live on each vendor's own site — but you can't find them by filename.** The board
> `images.photo` (visual identification) and `images.pinout` (the diagram a maker wires from) are
> hosted on each vendor's product/doc page. `board_backfill.extract_images` finds them by FILENAME
> pattern (`pinout`, `annotated-photo`, `isometric`, `layout-front`, …) — which matches
> `docs.espressif.com` naming and NOTHING else. Every non-Espressif vendor serves images from a CDN
> with opaque names (e.g. m5stack → `…/K150-stickS3_main-products_01.webp` on Aliyun OSS), so
> `images` is stuck at 17/90 (all Espressif). This spec grounds images **per vendor, by HTML
> context**, one vendor at a time. Verified against real fixtures on `origin/main`, 2026-09-11.
> (Extends SPEC-board-backfill-vendors.md; sibling to the doc-URL resolver registry.)

## Cited-page photo resolver (2026-12-04, docs/DARK-FACTORY.md build order item 6) — supersedes the registry below

The doc-page registry (the Architecture section below) is **no longer wired into the backfill**: it read a
*constructed* doc URL and picked one of several images (and pinouts) by filename or position, which a trusted gate
cannot publish. `images` is now a SOURCED field (`jr/board_backfill.SOURCED_FIELDS`): only a vendor FIELD source
(`jr/vendor_extractors/`) grounds it, from the one page the board record itself cites for the whole record
(`field: '*'`), and only `photo` is ever written. `jr/board_image_extractors.py` stays, unwired, with its unit tests.

**The rule: the page states exactly one product image for this board, or `images` is omitted.**
- **m5stack** (`docs.m5stack.com/en/...`, `vendor_extractors/m5stack.py`): no og:image; the photo is the first
  `<img alt="Preview">` of the gallery that directly follows the page's only `<h1>` (and its `SKU:` line). Two
  titles, a gallery that is not the title's, a first image that is no preview, or a foreign host: omitted.
- **adafruit** (`www.adafruit.com/product/<n>`), **lilygo** (`lilygo.cc/products/<slug>`), **sparkfun**
  (`www.sparkfun.com/<slug>.html`) (`vendor_extractors/page_image.og_photo`): the photo is the page's og:image
  (og:image and og:image:secure_url are one image when they name the same file; https, query dropped) when it is
  the only one, its host is the vendor's domain or a subdomain, its path names an image file (`.jpg .jpeg .png .webp
  .gif .avif`), and every schema.org Product / ProductGroup the page declares leads with that same file (a group
  naming no image leads with its first variant's). Two images, a foreign or lookalike host, an og:image with no file
  type, a product leading with another image, two products, an unreadable JSON-LD block: omitted.
- **dfrobot** (`wiki.dfrobot.com/dfr<sku>/`, 2026-12-05): the og:image rule above, own domain `dfrobot.com` (the image is
  on `dfimg.dfrobot.com`, a `.jpg.webp` file; the JSON-LD declares no Product). A literal space in the image path is
  percent-encoded (`page_image.image_url`, for every vendor).
- **lolin** (`www.wemos.cc/en/latest/<family>/<board>.html`, Sphinx, no og:image, 2026-12-05): the first `<img>` after the
  page's only `<h1>`, marked `alt="TOP_IMG"` (the board's top view, followed by `BOTTOM_IMG`), the page's only TOP_IMG,
  on `wemos.cc`. Two titles, the top shot not first, two top shots, an unmarked first image, a foreign host: omitted.
- **Candidates**: the one page of the vendor's pattern cited for `*` (or `images`); a page cited for another field
  (an accessory's) or two distinct pages: none, and nothing is fetched (`no_source_page`).
- **One cited document per board per run** (as for every field source): when the vendor doc page grounds a gated
  field, the photo waits for a later run; a product page that states both size and photo is read once for both.
- **Not registered**, measured 2026-12-04: heltec (every og:image is on `static.langshuai.site:6443`, and its
  Product leads with another photo), waveshare (both cited pages answer the bot 403 "Just a moment…").
- **Not registered**, measured 2026-12-05: seeed (wiki.seeedstudio.com: its og:image is the wiki's site-wide placeholder
  `wiki-platform/S-tempor.png`, the images under the title carry no product mark, and xiao-esp32s3 and xiao-esp32s3-sense
  cite one page that shows three boards). Measured yield for the other two: dfrobot 6 of 6, lolin 6 of 6 (12 of 17).

**Measured on the catalog** (every cited page, 2026-12-04): m5stack 19 photos, 13 of them identical to the photo
the record already has (m5stamp-s3 cites two pages: none); lilygo 10 photos (8 identical), 1 omitted (t-display-s3-amoled: og:image and its first
variant name different files); sparkfun 6; adafruit 14 photos, 3 omitted (og:image with no file type), 9 boards
cite no product page. Of the 13 boards with no `images`, 8 get a photo: 6 m5stack, lilygo-t-beam-supreme,
sparkfun-thing-plus-esp32-s3.

**Publishing**: `stage_backfill.PUBLISHED_FIELDS` includes `images`; the trusted gate re-derives it once a person
adds `images` to `jr/gated_fields.json` (human-only) and moves `jr-trusted`.

**A photo beside an existing pinout** (2026-12-05): `images` counts as missing while it has no `photo`, so the 60
boards whose block holds only a pinout are on the worklist (for a brand with an images source). The photo is written
INTO the existing block (`{pinout, photo}`, the pinout untouched and first), cited `field: images`. The tick's
publisher (`board_backfill.gated_only`) and the trusted gate (`scripts/check_claims.py`) take a head whose block equals
the base's plus `photo` as the gated addition `images`, re-derived like a new block; a head that adds a photo and
changes or removes anything else in the block FAILs "existing field changed or removed: images" (before this, such a
head added no gated field and was not judged as a backfill at all). Measured with the real modules on 2026-12-05:
11 of the 60 get a photo (adafruit 6, sparkfun 5); 9 cite no product page, 1 states an og:image with no file type, 39
are on brands with no images source yet (dfrobot 6, lolin 6, seeed 5, heltec 5, freenove 4, soldered 4,
unexpected-maker 4, espressif 3, waveshare 2, elecrow 1). Suite:
`jr/test_vendor_images_photo.py`; fixtures `jr/fixtures/vendor_images/` (SOURCES.md).

## Safety first — this field is flash-/wiring-critical
A wrong `images.pinout` is worse than a missing one: a maker wires from it and can fry a board.
So the bar is **high-confidence-or-omit**, stricter than ordinary cite-or-omit:
- An image is grounded as `pinout` ONLY when the page gives an explicit, vendor-specific signal that
  it IS the pinout diagram (a "Pinout"/"PinMap"/"Pin Map" section heading it sits under, or alt/title
  text saying pinout). A merely plausible product image is NEVER promoted to `pinout`.
- An image is grounded as `photo` ONLY when it is clearly the board's identifying product shot
  (vendor-specific signal: the hero/main-product image slot, or alt text naming the board). When in
  doubt, omit. A photo mis-pick is low-harm but still cite-or-omit.
- If a vendor's page yields neither with confidence, `images` stays omitted for that board. That is
  an acceptable, honest outcome — never guess.

## Architecture: a per-vendor image-extractor registry
Mirror the doc-URL resolver registry. Add:

`IMAGE_EXTRACTORS: dict[str, Callable[[raw_html, doc_url] -> dict | None]]`

- Keyed by brand. Each extractor returns `{"photo": url?, "pinout": url?}` (absolute URLs) or `None`.
- The **Espressif entry is the current `extract_images`**, unchanged — behaviour-preserving (its
  filename heuristic keeps working for `docs.espressif.com`).
- `_extract_for`/`backfill_board` calls `IMAGE_EXTRACTORS.get(brand, <espressif default>)` for the
  `images` field instead of the hardcoded `extract_images`. A brand with no image extractor yet
  falls back to the Espressif filename heuristic (which simply finds nothing on their CDN → omit, no
  regression, no bad data).
- Each vendor extractor encodes that vendor's page structure (how it marks a pinout section / hero
  image), derived from the REAL fixtures already committed under `jr/fixtures/board_backfill/`.

## Slice order (one vendor per PR; verify between — VERY slowly)
Same discipline as the resolver rollout. Each slice: study the real fixture(s), write the
vendor-specific context rule, TDD, prove on the fixture which boards ground a photo and/or pinout,
land through CI, watch the `images` count move, THEN next vendor.
1. **m5stack** — first (operator's ecosystem; fixtures already present). Determine from the real
   `m5stick-s3`/`m5cardputer`/`m5stack-core2` fixtures how m5stack marks the pinout diagram (section
   heading / anchor near the image) and the main product photo. Ground only what's unambiguous.
2. **adafruit** — its pinout diagrams live on a separate `/pinouts` guide page (noted in Slice 3);
   the extractor may need to follow that sub-page. Photo from the Learn hero.
3. **lilygo** — from its fixtures.
4. Tail vendors as they get doc resolvers.

## Non-goals (explicit)
- **`io.gpio_pins` (the numeric GPIO array — the trend's `pinout` field) is NOT this spec.** That
  needs a machine-readable pin *table*, a different extraction problem; its own later spec. This spec
  moves `images.photo` + `images.pinout` (the diagram *URL*), which is the `images` completion field.
- No LLM vision/classification. Grounding is deterministic HTML-context rules only — auditable,
  cite-or-omit, testable offline against the committed fixtures.
- No change to the doc-URL resolvers, stage_backfill, or the allocator.

## Guarantees
- **Deterministic & offline-testable.** Extractors take `(raw_html, doc_url)`; tested against the
  committed real fixtures. No network in tests.
- **No Espressif regression** — its extractor is the unchanged default; a golden test pins it.
- **High-confidence-or-omit** for `pinout` (safety), cite-or-omit for `photo`. Every grounded image
  is an absolute URL on the vendor's domain/CDN, carried with its `{field, url, verified}` source.
- **File ceiling** — if `board_backfill.py` nears ~900 lines, split image extractors into
  `jr/board_image_extractors.py`.

## Success signal
After the m5stack slice, the v2 trend's `boards.images` count rises by the number of m5stack boards
whose page yielded a confident photo and/or pinout diagram, and its momentum flips `flat → improving`
— the first movement on `images` since the series began. Measured, cited, one vendor at a time.
