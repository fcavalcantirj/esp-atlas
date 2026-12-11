---
id: esp32-s3-devkitc-1__operation-phantom32
type: recipe
board: esp32-s3-devkitc-1
firmware: operation-phantom32
status: unverified
chip_family: esp32-s3
flash:
  env: "doom_s3_devkit"
notes: "operation-phantom32 names this board as esp32-s3-devkitc-1 in its platformio.ini (env doom_s3_devkit); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-s3-devkitc-1."
sources:
- field: '*'
  url: https://github.com/MehaanM/Operation-Phantom32
  verified: '2026-12-11'
- field: flash.env
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L475
  verified: '2026-12-11'
- field: board
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L475
  verified: '2026-12-11'
---

# esp32-s3-devkitc-1 x operation-phantom32

`operation-phantom32` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `esp32-s3-devkitc-1` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L475
