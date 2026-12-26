---
id: m5stick-cplus__espaltherma
type: recipe
board: m5stick-cplus
firmware: espaltherma
status: unverified
chip_family: esp32
flash:
  method: release-bin
notes: "espaltherma names this board as m5stickcplus in its release (asset m5stickcplus.bin) (release v2.0.0); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stick-cplus."
sources:
- field: '*'
  url: https://github.com/raomin/ESPAltherma
  verified: '2026-12-25'
- field: board
  url: https://github.com/raomin/ESPAltherma/releases/tag/v2.0.0
  verified: '2026-12-25'
---

# m5stick-cplus x espaltherma

`espaltherma` declares `m5stickcplus` in its release; that name resolves to the catalogued board `m5stick-cplus` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `m5stickcplus` — https://github.com/raomin/ESPAltherma/releases/download/v2.0.0/m5stickcplus.bin
