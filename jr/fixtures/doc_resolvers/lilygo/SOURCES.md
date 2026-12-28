# lilygo wiki-page fixtures (download_mode resolver)

Each `<board-id>.wiki.html` is the board's page on LILYGO's documentation site exactly as `wiki.lilygo.cc` served it
(plain GET, the backfill's own User-Agent, no redirect), fetched 2026-12-24 for demand work
`resolver-4d1f466517db913ef570a8db`. Never edit their content.

| Fixture | URL | What its FAQ (`<h2 id="faq">`) states |
| --- | --- | --- |
| `lilygo-t-beam-supreme.wiki.html` | https://wiki.lilygo.cc/products/t-beam-series/t-beam-supreme/ | "Q. Cannot flash the program?" answered with the download-mode steps |
| `lilygo-t-deck.wiki.html` | https://wiki.lilygo.cc/products/t-deck-series/t-deck/ | "Q. Upload keeps failing?" answered with the download-mode steps |
| `lilygo-t-dongle-s3.wiki.html` | https://wiki.lilygo.cc/products/t-dongle-series/t-dongle-s3/ | "Q. Upload keeps failing?" answered with the download-mode steps |
| `lilygo-t-display-s3.wiki.html` | https://wiki.lilygo.cc/products/t-display-series/t-display-s3/ | the steps as a bold line over a bullet list, no Q./A. entry (a negative: not quotable whole) |
| `lilygo-t-beam.wiki.html` | https://wiki.lilygo.cc/products/t-beam-series/t-beam/ | "Q. Cannot flash firmware?" answered with BOOT steps that never name download mode (a negative) |
| `lilygo-t-watch-s3.wiki.html` | https://wiki.lilygo.cc/products/t-watch-series/t-watch-s3/ | BOOT steps that never name download mode (a negative) |
| `lilygo-t5-epaper-s3-pro.wiki.html` | https://wiki.lilygo.cc/products/t5-series/t5-e-paper-s3-pro/ | BOOT steps that never name download mode (a negative) |
| `lilygo-t-display.wiki.html` | https://wiki.lilygo.cc/products/t-display-series/t-display/ | nothing about download mode or BOOT (a negative) |
| `lilygo-t-display-s3-amoled.wiki.html` | https://wiki.lilygo.cc/products/t-display-series/t-display-s3-amoled/ | nothing about download mode or BOOT (a negative) |
| `lilygo-t-embed.wiki.html` | https://wiki.lilygo.cc/products/t-embed-series/t-embed/ | nothing about download mode or BOOT (a negative) |

The wiki has no T-QT Pro page (`t-qt-series/t-qt-pro/` answered 404 the same day).

## usb_serial (demand work `resolver-35658ca5d89364a53770f01a`, 2026-12-28)

The same fixtures, unedited, ground the usb_serial resolver (`jr/test_vendor_lilygo_usb_serial.py`): each page's one
Arduino IDE settings table (`<th>Arduino IDE Setting</th><th>Value</th>`, under the Quick Start). The table rows were
re-checked live on 2026-12-28 for T-Deck ("Hardware CDC and JTAG"), T-Embed and T-Display-S3-AMOLED ("CDC and JTAG").

| Fixture | Board row | USB Mode row | USB CDC On Boot row | usb_serial |
| --- | --- | --- | --- | --- |
| `lilygo-t-deck.wiki.html` | ESP32S3 Dev Module | Hardware CDC and JTAG | Enable | native-usb-serial-jtag |
| `lilygo-t-dongle-s3.wiki.html` | ESP32S3 Dev Module | Hardware CDC and JTAG | Enable | native-usb-serial-jtag |
| `lilygo-t5-epaper-s3-pro.wiki.html` | ESP32S3 Dev Module | Hardware CDC and JTAG | Enabled | native-usb-serial-jtag |
| `lilygo-t-display-s3-amoled.wiki.html` | ESP32S3 Dev Module | CDC and JTAG | Enable | native-usb-serial-jtag |
| `lilygo-t-embed.wiki.html` | ESP32S3 Dev Module | CDC and JTAG | Enable | native-usb-serial-jtag |
| `lilygo-t-beam-supreme.wiki.html` | ESP32S3 Dev Module | CDC and JTAG | Enable | native-usb-serial-jtag (the record's authored value) |
| `lilygo-t-display-s3.wiki.html` | ESP32S3 Dev Module | CDC and JTAG | Enable | native-usb-serial-jtag (the record's authored value) |
| `lilygo-t-watch-s3.wiki.html` | ESP32S3 Dev Module | UART0/Hardware CDC (the Upload Mode's value) | Enabled | none (a negative) |
| `lilygo-t-beam.wiki.html` | ESP32 Dev Module | — | — | none (a negative: no USB-Serial-JTAG) |
| `lilygo-t-display.wiki.html` | ESP32 Dev Module | — | — | none (a negative: no USB-Serial-JTAG) |

No wiki page exists for T-QT Pro (404), so that board stays without a usb_serial source.
