---
id: m5atom-lite__espaltherma
type: recipe
board: m5atom-lite
firmware: espaltherma
status: unverified
chip_family: esp32
flash:
  method: release-bin
notes: "espaltherma names this board as m5stack-atom in its release (asset m5stack-atom.bin) (release v2.0.0); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5atom-lite."
sources:
- field: '*'
  url: https://github.com/raomin/ESPAltherma
  verified: '2026-12-25'
- field: board
  url: https://github.com/raomin/ESPAltherma/releases/tag/v2.0.0
  verified: '2026-12-25'
- field: board
  url: https://github.com/raomin/ESPAltherma/blob/main/platformio.ini#L125
  verified: '2026-12-25'
---

# m5atom-lite x espaltherma

`espaltherma` declares `m5stack-atom` in its release; that name resolves to the catalogued board `m5atom-lite` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `m5stack-atom` — https://github.com/raomin/ESPAltherma/releases/download/v2.0.0/m5stack-atom.bin
- rank 2 platformio: `m5stack-atom` — https://github.com/raomin/ESPAltherma/blob/main/platformio.ini#L125
