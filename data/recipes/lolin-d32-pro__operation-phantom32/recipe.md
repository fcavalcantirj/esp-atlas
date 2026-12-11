---
id: lolin-d32-pro__operation-phantom32
type: recipe
board: lolin-d32-pro
firmware: operation-phantom32
status: unverified
chip_family: esp32
flash:
  env: "doom_lolin_d32_pro"
notes: "operation-phantom32 names this board as lolin_d32_pro in its platformio.ini (env doom_lolin_d32_pro); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lolin-d32-pro."
sources:
- field: '*'
  url: https://github.com/MehaanM/Operation-Phantom32
  verified: '2026-12-11'
- field: flash.env
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L243
  verified: '2026-12-11'
- field: board
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L243
  verified: '2026-12-11'
---

# lolin-d32-pro x operation-phantom32

`operation-phantom32` declares `lolin_d32_pro` in its platformio.ini; that name resolves to the catalogued board `lolin-d32-pro` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `lolin_d32_pro` — https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L243
