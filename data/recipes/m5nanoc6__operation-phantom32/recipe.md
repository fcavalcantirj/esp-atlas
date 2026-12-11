---
id: m5nanoc6__operation-phantom32
type: recipe
board: m5nanoc6
firmware: operation-phantom32
status: unverified
chip_family: esp32-c6
flash:
  env: "doom_nanoc6"
notes: "operation-phantom32 names this board as m5stack-nanoc6 in its platformio.ini (env doom_nanoc6); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5nanoc6."
sources:
- field: '*'
  url: https://github.com/MehaanM/Operation-Phantom32
  verified: '2026-12-11'
- field: flash.env
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L903
  verified: '2026-12-11'
- field: board
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L903
  verified: '2026-12-11'
---

# m5nanoc6 x operation-phantom32

`operation-phantom32` declares `m5stack-nanoc6` in its platformio.ini; that name resolves to the catalogued board `m5nanoc6` (esp32-c6). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stack-nanoc6` — https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L903
