---
id: um-feathers3__operation-phantom32
type: recipe
board: um-feathers3
firmware: operation-phantom32
status: unverified
chip_family: esp32-s3
flash:
  env: "doom_feathers3_um"
notes: "operation-phantom32 names this board as um_feathers3 in its platformio.ini (env doom_feathers3_um); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names um-feathers3."
sources:
- field: '*'
  url: https://github.com/MehaanM/Operation-Phantom32
  verified: '2026-12-11'
- field: flash.env
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L654
  verified: '2026-12-11'
- field: board
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L654
  verified: '2026-12-11'
---

# um-feathers3 x operation-phantom32

`operation-phantom32` declares `um_feathers3` in its platformio.ini; that name resolves to the catalogued board `um-feathers3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `um_feathers3` — https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L654
