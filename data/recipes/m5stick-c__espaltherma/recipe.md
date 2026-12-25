---
id: m5stick-c__espaltherma
type: recipe
board: m5stick-c
firmware: espaltherma
status: unverified
chip_family: esp32
flash:
  method: release-bin
notes: "espaltherma names this board as m5stickc in its release (asset m5stickc.bin) (release v2.0.0); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stick-c."
sources:
- field: '*'
  url: https://github.com/raomin/ESPAltherma
  verified: '2026-12-25'
- field: board
  url: https://github.com/raomin/ESPAltherma/releases/tag/v2.0.0
  verified: '2026-12-25'
- field: board
  url: https://github.com/raomin/ESPAltherma/blob/main/platformio.ini#L95
  verified: '2026-12-25'
- field: board
  url: https://github.com/raomin/ESPAltherma/blob/main/platformio.ini#L99
  verified: '2026-12-25'
- field: board
  url: https://github.com/raomin/ESPAltherma/blob/main/platformio.ini#L104
  verified: '2026-12-25'
---

# m5stick-c x espaltherma

`espaltherma` declares `m5stickc` in its release; that name resolves to the catalogued board `m5stick-c` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `m5stickc` — https://github.com/raomin/ESPAltherma/releases/download/v2.0.0/m5stickc.bin
- rank 2 platformio: `m5stick-c` — https://github.com/raomin/ESPAltherma/blob/main/platformio.ini#L95
- rank 2 platformio: `m5stick-c` — https://github.com/raomin/ESPAltherma/blob/main/platformio.ini#L99
- rank 2 platformio: `m5stick-c` — https://github.com/raomin/ESPAltherma/blob/main/platformio.ini#L104
