---
id: m5atom-lite__flipper-tesla-fsd
type: recipe
board: m5atom-lite
firmware: flipper-tesla-fsd
status: unverified
chip_family: esp32
notes: "flipper-tesla-fsd names this board as m5stack-atom in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5atom-lite."
sources:
- field: '*'
  url: https://github.com/hypery11/flipper-tesla-fsd
  verified: '2026-12-18'
- field: board
  url: https://github.com/hypery11/flipper-tesla-fsd/blob/main/esp32/platformio.ini#L31
  verified: '2026-12-18'
---

# m5atom-lite x flipper-tesla-fsd

`flipper-tesla-fsd` declares `m5stack-atom` in its platformio.ini; that name resolves to the catalogued board `m5atom-lite` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `m5stack-atom` — https://github.com/hypery11/flipper-tesla-fsd/blob/main/esp32/platformio.ini#L31
