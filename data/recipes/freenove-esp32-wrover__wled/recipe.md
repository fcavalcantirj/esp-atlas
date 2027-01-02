---
id: freenove-esp32-wrover__wled
type: recipe
board: freenove-esp32-wrover
firmware: wled
status: unverified
chip_family: esp32
flash:
  method: release-bin
notes: "wled names this board as ESP32_WROVER in its release (asset WLED_16.1.0_ESP32_WROVER.bin) (release v16.1.0); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names freenove-esp32-wrover."
sources:
- field: '*'
  url: https://github.com/wled/WLED
  verified: '2026-12-31'
- field: board
  url: https://github.com/wled/WLED/releases/tag/v16.1.0
  verified: '2026-12-31'
---

# freenove-esp32-wrover x wled

`wled` declares `ESP32_WROVER` in its release; that name resolves to the catalogued board `freenove-esp32-wrover` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `ESP32_WROVER` — https://github.com/wled/WLED/releases/download/v16.1.0/WLED_16.1.0_ESP32_WROVER.bin
