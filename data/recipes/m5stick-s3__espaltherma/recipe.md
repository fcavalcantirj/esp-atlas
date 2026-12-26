---
id: m5stick-s3__espaltherma
type: recipe
board: m5stick-s3
firmware: espaltherma
status: unverified
chip_family: esp32-s3
flash:
  method: release-bin
notes: "espaltherma names this board as m5sticks3 in its release (asset m5sticks3.bin) (release v2.0.0); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stick-s3."
sources:
- field: '*'
  url: https://github.com/raomin/ESPAltherma
  verified: '2026-12-25'
- field: board
  url: https://github.com/raomin/ESPAltherma/releases/tag/v2.0.0
  verified: '2026-12-25'
---

# m5stick-s3 x espaltherma

`espaltherma` declares `m5sticks3` in its release; that name resolves to the catalogued board `m5stick-s3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `m5sticks3` — https://github.com/raomin/ESPAltherma/releases/download/v2.0.0/m5sticks3.bin
