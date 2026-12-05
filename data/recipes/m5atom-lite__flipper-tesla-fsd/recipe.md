---
id: m5atom-lite__flipper-tesla-fsd
type: recipe
board: m5atom-lite
firmware: flipper-tesla-fsd
status: unverified
chip_family: esp32
notes: "flipper-tesla-fsd names this board as m5stack-atom in its release; derived from the repo's own build files, not verified on hardware."
sources:
- field: '*'
  url: https://github.com/hypery11/flipper-tesla-fsd
  verified: '2026-12-05'
- field: board
  url: https://github.com/hypery11/flipper-tesla-fsd/blob/main/esp32/platformio.ini#L31
  verified: '2026-12-05'
---

# m5atom-lite x flipper-tesla-fsd

`flipper-tesla-fsd` declares `m5stack-atom` in its release; that name resolves to the catalogued board `m5atom-lite` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `m5stack-atom` — https://github.com/hypery11/flipper-tesla-fsd/blob/main/esp32/platformio.ini#L31
