---
id: esp32-s3-devkitc-1__mycilasafeboot
type: recipe
board: esp32-s3-devkitc-1
firmware: mycilasafeboot
status: unverified
chip_family: esp32-s3
flash:
  env: "esp32-s3-devkitc-1"
notes: "mycilasafeboot names this board as esp32-s3-devkitc-1 in its platformio.ini (env esp32-s3-devkitc-1); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-s3-devkitc-1."
sources:
- field: '*'
  url: https://github.com/mathieucarbou/MycilaSafeBoot
  verified: '2026-12-17'
- field: flash.env
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L129
  verified: '2026-12-17'
- field: board
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L129
  verified: '2026-12-17'
- field: board
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/.github/workflows/build.yml
  verified: '2026-12-17'
---

# esp32-s3-devkitc-1 x mycilasafeboot

`mycilasafeboot` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `esp32-s3-devkitc-1` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L129
- rank 3 ci: `esp32-s3-devkitc-1` — https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/.github/workflows/build.yml
