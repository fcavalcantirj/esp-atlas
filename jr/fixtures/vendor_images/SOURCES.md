# Fixtures for the board photo resolver (jr/test_vendor_images_photo.py)

Each `.html` is the page as served on 2026-12-04 to Jr's fetcher (User-Agent `esp-atlas-jr/0.1`), with the body of
every `<script>` that is not `application/ld+json` and of every `<style>` emptied (the tags stay). Everything the
extractors read (`<meta>`, `<h1>`, `<img>`, the schema.org JSON-LD) is byte-for-byte as served. `sha256` is of the
page as served, before the emptying.

| Fixture | URL | sha256 (as served) | Bytes |
|---|---|---|---|
| m5stack-core.html | https://docs.m5stack.com/en/core/basic | 96f6a07849f857bdbe6cb01384fd02e5d0da3549656542d7149139fbb6569421 | 172394 |
| m5stack-cores3-se.html | https://docs.m5stack.com/en/products/sku/K128-SE | 6ed1cd3331b1a4ef9385b99a0d444f3ad121613ed24b01590b16a303f78f2294 | 175842 |
| lilygo-t-beam-supreme.html | https://lilygo.cc/products/t-beam-supreme | 7f777f16bbd44ce46c621ebc7cff0062c3ab665af90f5208df518813e993423e | 609320 |
| sparkfun-thing-plus-esp32-s3.html | https://www.sparkfun.com/sparkfun-thing-plus-esp32-s3.html | dcb05a63a8228968c650a47bb91b97ccf574d8e7c5c90d919daeba837f35ad69 | 583409 |
| adafruit-feather-esp32-s2-reverse-tft.html | https://www.adafruit.com/product/5345 | 93dc6e6cfb739041106d3a0a0b7c89234595e9bed0f2bf741379da78d7caa50c | 109345 |
| heltec-wireless-paper.html | https://heltec.org/project/wireless-paper/ | 59b4aceb2b62ce83767a0ade28471c6290ff43fb1f8f15b1a270efa593ba1c52 | 904782 |

The lines each test reads:
- m5stack-core: `<h1 id="basic" data-id="Basic">Basic</h1> <p><span class="product-sku">SKU:K001</span></p><div
  class="carousel-container" …>`, first `<img … alt="Preview">` `…/core/basic/basic_01.webp`.
- m5stack-cores3-se: the same structure (`SKU:K128-SE`), first gallery image `…/M5CORES3%20SE/4.webp`; its PinMap
  section embeds `…/7d8564d8e14a62cbb1f6b8a718ceb9c.png`, which is never the photo.
- lilygo-t-beam-supreme: `og:image` `http://lilygo.cc/cdn/shop/files/LILYGO-T-BEAM_10_3bb8….jpg?v=1739257071` and
  `og:image:secure_url` the same over https; its schema.org Product names no image.
- sparkfun-thing-plus-esp32-s3: `og:image` `https://www.sparkfun.com/media/catalog/product/W/R/WRL-24408-ESP-32-S3-Feature.jpg?optimize=low&amp;…`;
  the Product's `image` is the same file.
- adafruit-feather-esp32-s2-reverse-tft: `og:image` `https://www.adafruit.com/images/480x360/5345-00` (no file type).
- heltec-wireless-paper: `og:image` `https://static.langshuai.site:6443/media/52142a64a31740b5a32dd5e0f83ecf94.png`
  (a foreign host); the Product's first image is `https://static.heltec.org/media/e97336fff46149cd86bf840d420464e0.png`
  (another photo: the board in an acrylic case).
- The adafruit 5300 product page is `jr/fixtures/doc_resolvers/adafruit/adafruit-feather-esp32-s2-tft.html`
  (`og:image` `…/480x360/5300-06.jpg`; Product images lead with `…/970x728/5300-06.jpg`).

The `.board.md` files are the catalog records as of origin/main 7e63ee4b.
