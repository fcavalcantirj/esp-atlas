---
id: m5stack-cores3-se__operation-phantom32
type: recipe
board: m5stack-cores3-se
firmware: operation-phantom32
status: unverified
chip_family: esp32-s3
flash:
  env: "doom_cores3_se"
notes: "operation-phantom32 names this board as m5stack-cores3-se in its platformio.ini (env doom_cores3_se); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stack-cores3-se."
sources:
- field: '*'
  url: https://github.com/MehaanM/Operation-Phantom32
  verified: '2026-12-11'
- field: flash.env
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L714
  verified: '2026-12-11'
- field: board
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L714
  verified: '2026-12-11'
---

# m5stack-cores3-se x operation-phantom32

`operation-phantom32` declares `m5stack-cores3-se` in its platformio.ini; that name resolves to the catalogued board `m5stack-cores3-se` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stack-cores3-se` — https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L714
