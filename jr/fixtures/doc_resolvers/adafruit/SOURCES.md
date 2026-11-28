# adafruit doc-resolver fixtures

Each `.html` is the page exactly as served (GET with the backfill bot's User-Agent, no edits), fetched
2026-11-28. They ground the adafruit `dimensions_mm` extractor (`jr/vendor_extractors/adafruit.py`).

| fixture | URL | states dimensions |
|---|---|---|
| `adafruit-feather-esp32-s2-tft.html` | https://www.adafruit.com/product/5300 | yes: `Product Dimensions: 52.4mm x 22.8mm x 7.2mm / 2.1" x 0.9" x 0.3"` |
| `adafruit-feather-esp32-s2-reverse-tft.html` | https://www.adafruit.com/product/5345 | yes: `Product Dimensions: 52.0mm x 23.0mm x 9.7mm / 2.0" x 0.9" x 0.4"` |
| `adafruit-feather-esp32-s3-tft.html` | https://www.adafruit.com/product/5483 | yes: `Product Dimensions: 52.5mm x 22.8mm x 9.5mm / 2.1" x 0.9" x 0.4"` |
| `adafruit-feather-esp32-c6.html` | https://www.adafruit.com/product/5933 | no |

`adafruit-feather-esp32-s2-tft.board.md` is the catalog record `data/boards/adafruit/adafruit-feather-esp32-s2-tft/board.md`
frozen as on main at fd5feb2b (pre-backfill), the input of the stage → trusted claims gate test.
