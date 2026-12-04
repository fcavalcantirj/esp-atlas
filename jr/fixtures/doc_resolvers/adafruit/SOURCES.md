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
