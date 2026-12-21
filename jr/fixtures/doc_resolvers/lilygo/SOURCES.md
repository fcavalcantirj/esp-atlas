# lilygo doc-resolver fixtures

Each `.html` is the page exactly as served (GET with the backfill bot's User-Agent, no edits), fetched
on the dates below. They ground the lilygo extractors in `jr/vendor_extractors/lilygo.py`.

## `dimensions_mm` (LILYGO wiki product pages, fetched 2026-12-21)

The `lilygo.cc/products/<slug>` store page states no board size in text (only in pictures); the product's page on
LILYGO's own documentation site, `wiki.lilygo.cc/products/<series>/<slug>/`, does, as a "Dimensions" row of its
specification table (rendered `<td>Dimensions</td><td>100 × 68 × 11 mm</td>`). Some wiki pages carry only a
"Dimensions" / "Dimension Diagram" heading over a drawing: no size in text.

| fixture | URL | states dimensions |
|---|---|---|
| `lilygo-t-deck.html` | https://wiki.lilygo.cc/products/t-deck-series/t-deck/ | yes: `Dimensions` `100 × 68 × 11 mm` |
| `lilygo-t-embed.html` | https://wiki.lilygo.cc/products/t-embed-series/t-embed/ | yes: `Dimensions` `95.4 × 36.4 mm` |
| `lilygo-t-watch-s3.html` | https://wiki.lilygo.cc/products/t-watch-series/t-watch-s3/ | yes: `Dimensions` `51.5 × 42 × 20 mm (without strap)` |
| `lilygo-t-beam-supreme.html` | https://wiki.lilygo.cc/products/t-beam-series/t-beam-supreme/ | yes: `Dimensions` `114 × 33 × 28 mm` |
| `lilygo-t5-epaper-s3-pro.html` | https://wiki.lilygo.cc/products/t5-series/t5-e-paper-s3-pro/ | yes: `Dimensions` `129 × 69 × 11 mm` |
| `lilygo-t-display-s3.html` | https://wiki.lilygo.cc/products/t-display-series/t-display-s3/ | no (a "Dimension Diagram" drawing) |
| `lilygo-t-beam.html` | https://wiki.lilygo.cc/products/t-beam-series/t-beam/ | no (a "Dimensions" drawing) |
| `lilygo-t-display.html` | https://wiki.lilygo.cc/products/t-display-series/t-display/ | no (a "Dimensions" drawing) |
| `lilygo-t-display-s3-amoled.html` | https://wiki.lilygo.cc/products/t-display-series/t-display-s3-amoled/ | no (a "Dimensions" drawing) |
| `lilygo-t-dongle-s3.html` | https://wiki.lilygo.cc/products/t-dongle-series/t-dongle-s3/ | no (a "Dimensions" drawing) |

`lilygo-t-deck.board.md` is the catalog record `data/boards/lilygo/lilygo-t-deck/board.md` frozen as on main at
8f84e789 (pre-backfill), the input of the stage → trusted claims gate test.
