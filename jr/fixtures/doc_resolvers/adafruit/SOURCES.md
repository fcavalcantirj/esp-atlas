# adafruit doc-resolver fixtures

Each `.html` is the page exactly as served (GET with the backfill bot's User-Agent, no edits), fetched
on the dates below. They ground the adafruit extractors in `jr/vendor_extractors/adafruit.py`.

## `dimensions_mm` (product pages, fetched 2026-11-28)

| fixture | URL | states dimensions |
|---|---|---|
| `adafruit-feather-esp32-s2-tft.html` | https://www.adafruit.com/product/5300 | yes: `Product Dimensions: 52.4mm x 22.8mm x 7.2mm / 2.1" x 0.9" x 0.3"` |
| `adafruit-feather-esp32-s2-reverse-tft.html` | https://www.adafruit.com/product/5345 | yes: `Product Dimensions: 52.0mm x 23.0mm x 9.7mm / 2.0" x 0.9" x 0.4"` |
| `adafruit-feather-esp32-s3-tft.html` | https://www.adafruit.com/product/5483 | yes: `Product Dimensions: 52.5mm x 22.8mm x 9.5mm / 2.1" x 0.9" x 0.4"` |
| `adafruit-feather-esp32-c6.html` | https://www.adafruit.com/product/5933 | no |

`adafruit-feather-esp32-s2-tft.board.md` is the catalog record `data/boards/adafruit/adafruit-feather-esp32-s2-tft/board.md`
frozen as on main at fd5feb2b (pre-backfill), the input of the stage → trusted claims gate test.

## `download_mode` (Learn guide Factory Reset pages, fetched 2026-11-29)

The "Step 2. Enter ROM bootloader mode" steps of each Learn guide's Factory Reset page.

| fixture | URL | states the ROM bootloader steps |
|---|---|---|
| `adafruit-funhouse.factory-reset.html` | https://learn.adafruit.com/adafruit-funhouse/factory-reset | yes: `To enter the bootloader: Press and hold the BOOT/DFU button down. Don't let go of it yet! Press and release the Reset button. You should still have the BOOT/DFU button pressed while you do this. Now you can release the BOOT/DFU button.` |
| `adafruit-qt-py-esp32-s3.factory-reset.html` | https://learn.adafruit.com/adafruit-qt-py-esp32-s3/factory-reset | yes: the same passage |
| `adafruit-feather-esp32-s2-tft.factory-reset.html` | https://learn.adafruit.com/adafruit-esp32-s2-tft-feather/factory-reset | yes: the same passage |
| `adafruit-qt-py-esp32.factory-reset.html` | https://learn.adafruit.com/adafruit-qt-py-esp32-pico/factory-reset | no |

`adafruit-funhouse.board.md` and `adafruit-qt-py-esp32-s3.board.md` are the catalog records
`data/boards/adafruit/<id>/board.md` frozen as on main at 6ac77298 (pre-backfill), the inputs of the backfill and
stage → trusted claims gate tests.

## `dimensions_mm` for a board that cites only its Learn guide (fetched 2026-12-07)

Demand work resolver-cccfbf4d131803d86b892949. A Learn guide states no size in text ("dimensions are in inches" under
a fab print drawing); it names its board's product page as the one product badged "Primary", and that page states it.

| fixture | URL | states |
|---|---|---|
| `adafruit-funhouse.guide.html` | https://learn.adafruit.com/adafruit-funhouse | one Primary product: 4985 |
| `adafruit-funhouse.html` | https://www.adafruit.com/product/4985 | `Dimensions: Overall length: 85mm Width: 56mm Height: 10.8mm` |
| `adafruit-magtag.guide.html` | https://learn.adafruit.com/adafruit-magtag | one Primary product: 4800 |
| `adafruit-magtag.html` | https://www.adafruit.com/product/4800 | `Product Dimensions: 80.0mm x 53.5mm x 12.0mm / 3.1" x 2.1" x 0.5"` |
| `adafruit-qualia-esp32-s3.guide.html` | https://learn.adafruit.com/adafruit-qualia-esp32-s3-for-rgb666-displays | one Primary product: 5800 |
| `adafruit-qualia-esp32-s3.html` | https://www.adafruit.com/product/5800 | `Product Dimensions: 57.3mm x 44.4mm x 7.1mm / 2.3" x 1.7" x 0.3"` |
| `adafruit-qt-py-esp32.guide.html` | https://learn.adafruit.com/adafruit-qt-py-esp32-pico | one Primary product: 5395 |
| `adafruit-qt-py-esp32.html` | https://www.adafruit.com/product/5395 | `Product Dimensions: 22.0mm x 17.9mm x 5.9mm / 0.9" x 0.7" x 0.2"` |
| `adafruit-pycamera-s3.guide.html` | https://learn.adafruit.com/adafruit-memento-camera-board | one Primary product: 5420 ("MEMENTO - Python Programmable DIY Camera - Bare Board") |
| `adafruit-pycamera-s3.html` | https://www.adafruit.com/product/5420 | `Product Dimensions: 63.6mm x 63.3mm x 13.0mm / 2.5" x 2.5" x 0.5"` |
| `adafruit-sparkle-motion-stick.guide.html` | https://learn.adafruit.com/adafruit-sparkle-motion-stick | two Primary products (6332 the board, 6333 its enclosure kit): names no one page |
| `adafruit-metro-esp32-s3.html` | https://www.adafruit.com/product/5500 | no: its Technical Details hold only a revision history |

`adafruit-magtag.board.md` and `adafruit-qt-py-esp32.board.md` are the catalog records `data/boards/adafruit/<id>/board.md`
frozen as on main at e4967f87 (pre-backfill), the inputs of the backfill and stage → trusted claims gate tests.
