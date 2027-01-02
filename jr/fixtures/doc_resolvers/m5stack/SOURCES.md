# m5stack doc-page fixtures (download_mode resolver)

Each file is the page exactly as `docs.m5stack.com` served it (plain GET, the backfill's own User-Agent), fetched
2026-12-16 for demand work `resolver-bd89e838b9e40c067108c5df`. Never edit their content.

| Fixture | URL | What it states |
| --- | --- | --- |
| `m5atoms3.html` | https://docs.m5stack.com/en/core/AtomS3 | a `tip` box titled "Download Mode" |
| `m5atoms3-lite.html` | https://docs.m5stack.com/en/core/AtomS3%20Lite | a `tip` box titled "Download Mode " |
| `m5cardputer.html` | https://docs.m5stack.com/en/core/Cardputer | an `<h3 id="download-mode">` section |
| `m5nanoc6.html` | https://docs.m5stack.com/en/core/M5NanoC6 | an `<h3 id="download-mode">` section |
| `m5stick-cplus2.html` | https://docs.m5stack.com/en/core/M5StickC%20PLUS2 | no download-mode section (the negative) |

## usb_serial resolver

Fetched 2026-12-20 the same way (plain GET, the backfill's own User-Agent) for demand work
`resolver-4159ba53d429e79a2ec02bf0`. Never edit their content.

| Fixture | URL | What it states |
| --- | --- | --- |
| `m5atom-lite.html` | https://docs.m5stack.com/en/core/ATOM%20Lite | a "USB Driver" section naming the FTDI VCP driver |
| `m5stick-c.html` | https://docs.m5stack.com/en/core/m5stickc | a "USB Driver" section naming the FTDI driver |
| `m5stick-cplus.html` | https://docs.m5stack.com/en/core/m5stickc_plus | a "USB Driver" section naming the FTDI driver |
| `m5stack-core.html` | https://docs.m5stack.com/en/core/basic | a "USB Driver" section naming two chip versions, CP2104 and CH9102 (the negative) |

The 2026-12-16 fixtures above serve as negatives too: `m5atoms3.html` has no "USB Driver" section, and
`m5stick-cplus2.html` names CH9102 in its section and another product's CH552 in its comparison table.

## dimensions_mm resolver

Fetched 2026-12-30 the same way (plain GET following redirects, the backfill's own User-Agent) for demand work
`resolver-a33ba4d618af789b189390cc`. Each URL is the one the board record cites for `*`; the page it redirects to is
noted. Never edit their content.

| Fixture | URL (redirects to) | What it states |
| --- | --- | --- |
| `m5stack-fire.html` | https://docs.m5stack.com/en/core/fire (`/en/core/Fire`) | spec row "Product Size" 54.0 x 54.0 x 28.6mm |
| `m5stack-core-aws.html` | https://docs.m5stack.com/en/core/core2_for_aws (`/en/core/Core2_for_AWS`) | spec row "Product Size" 54.0 x 54.0 x 23.5mm |
| `m5stack-cores3-se.html` | https://docs.m5stack.com/en/products/sku/K128-SE (`/en/core/CoreS3-SE`) | spec row "Product Size" 54.0 x 54.0 x 16.5mm |
| `m5stick-s3.html` | https://docs.m5stack.com/en/core/StickS3 | spec row "Product Size" 48.0 x 24.0 x 15.0mm |
| `m5stack-cores3.html` | https://docs.m5stack.com/en/core/CoreS3 | a "Product Size" cell naming two sizes, "Whole set (CoreS3+DinBase)" and "Main unit (CoreS3)" (the negative) |

The 2026-12-20 fixtures `m5stack-core.html` (54.0 × 54.0 × 17.0 mm), `m5stick-c.html` (48.2 x 25.5 x 13.7mm) and
`m5stick-cplus.html` (48.0 x 24.0 x 13.5mm) state the same spec row. `m5atoms3.html` is a negative too: its prose says
"The product size is 24.0 x 24.0 x 13.0mm" and its spec row 24.0 x 24.0 x 12.9mm.

`m5stack-fire.board.md` is the catalog record `data/boards/m5stack/m5stack-fire/board.md` frozen as on this branch at
22748a3d (before any dimensions backfill), the input of the backfill tests: once the tick fills the live record's size it
would be `complete` and test nothing.

## download_mode from the UiFlow2 Quick Start guide

Fetched 2027-01-02 the same way (plain GET, the backfill's own User-Agent) for demand work
`resolver-0f6c35d9ecc08abc3cfa897e`. The docs pages of these boards have no "Download Mode" section; each names its own
"<Product> UiFlow2 Quick Start" guide, whose "Flash UiFlow2 Firmware" step states how the device enters download mode.
Never edit their content.

| Fixture | URL | What it states |
| --- | --- | --- |
| `m5stack-core.uiflow2.html` | https://docs.m5stack.com/en/uiflow2/m5core/program | "Connect the device to the computer with a USB cable. After the device powers on, plug in the USB port to enter download mode." |
| `m5stack-core2.uiflow2.html` | https://docs.m5stack.com/en/uiflow2/m5core2/program | the same sentences, for Core2 (Core2 for AWS names it as its own too, but it is titled "Core2": the negative for the product check) |
| `m5stack-fire.uiflow2.html` | https://docs.m5stack.com/en/uiflow2/m5fire/program | "Enter download mode: connect the device to the computer with a USB cable." |
| `m5atom-lite.uiflow2.html` | https://docs.m5stack.com/en/uiflow2/atomlite/program | "After the device powers on, plugging in the USB port will automatically enter download mode." |
| `m5stick-c.uiflow2.html` | https://docs.m5stack.com/en/uiflow2/m5stickc/program | its flashing step never names download mode (the negative) |
| `m5stick-cplus2.uiflow2.html` | https://docs.m5stack.com/en/uiflow2/m5stickcplus2/program | its flashing step never names download mode (the negative) |
| `m5stack-core2.html` | https://docs.m5stack.com/en/core/core2 | the Core2 docs page: no "Download Mode" section, names "Core2 UiFlow2 Quick Start" |
| `m5stamp-c3.html` | https://docs.m5stack.com/en/core/Stamp_C3 | the Stamp-C3 docs page: no "Download Mode" section and no UiFlow2 Quick Start (the negative) |

The 2026-12 docs-page fixtures `m5stack-core.html`, `m5stack-core-aws.html`, `m5stack-fire.html`, `m5atom-lite.html` and
`m5stick-c.html` name their guides the same way ("Basic UiFlow2 Quick Start", "Core2 for AWS UiFlow2 Quick Start" → the
Core2 guide, "Fire UiFlow2 Quick Start", "Atom-Lite UiFlow2 Quick Start", "StickC UiFlow2 Quick Start").
