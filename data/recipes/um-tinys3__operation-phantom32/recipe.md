---
id: um-tinys3__operation-phantom32
type: recipe
board: um-tinys3
firmware: operation-phantom32
status: unverified
chip_family: esp32-s3
flash:
  env: "doom_tinys3"
notes: "operation-phantom32 names this board as um_tinys3 in its platformio.ini (env doom_tinys3); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names um-tinys3."
sources:
- field: '*'
  url: https://github.com/MehaanM/Operation-Phantom32
  verified: '2026-12-11'
- field: flash.env
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L535
  verified: '2026-12-11'
- field: board
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L535
  verified: '2026-12-11'
---

# um-tinys3 x operation-phantom32

`operation-phantom32` declares `um_tinys3` in its platformio.ini; that name resolves to the catalogued board `um-tinys3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `um_tinys3` — https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L535
