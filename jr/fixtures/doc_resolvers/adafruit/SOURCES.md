# adafruit doc-resolver fixtures

Each `.html` is the page exactly as served (GET with the backfill bot's User-Agent, no edits), fetched
2026-11-29. They ground the adafruit `download_mode` extractor (`jr/vendor_extractors/adafruit.py`): the
"Step 2. Enter ROM bootloader mode" steps of each Learn guide's Factory Reset page.

| fixture | URL | states the ROM bootloader steps |
|---|---|---|
| `adafruit-funhouse.factory-reset.html` | https://learn.adafruit.com/adafruit-funhouse/factory-reset | yes: `To enter the bootloader: Press and hold the BOOT/DFU button down. Don't let go of it yet! Press and release the Reset button. You should still have the BOOT/DFU button pressed while you do this. Now you can release the BOOT/DFU button.` |
| `adafruit-qt-py-esp32-s3.factory-reset.html` | https://learn.adafruit.com/adafruit-qt-py-esp32-s3/factory-reset | yes: the same passage |
| `adafruit-feather-esp32-s2-tft.factory-reset.html` | https://learn.adafruit.com/adafruit-esp32-s2-tft-feather/factory-reset | yes: the same passage |
| `adafruit-qt-py-esp32.factory-reset.html` | https://learn.adafruit.com/adafruit-qt-py-esp32-pico/factory-reset | no |

`adafruit-funhouse.board.md` and `adafruit-qt-py-esp32-s3.board.md` are the catalog records
`data/boards/adafruit/<id>/board.md` frozen as on main at 6ac77298 (pre-backfill), the inputs of the backfill and
stage → trusted claims gate tests.
