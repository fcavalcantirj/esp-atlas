---
id: esp32-s3-box__mycilasafeboot
type: recipe
board: esp32-s3-box
firmware: mycilasafeboot
status: unverified
chip_family: esp32-s3
flash:
  env: "esp32s3box"
notes: "mycilasafeboot names this board as esp32s3box in its platformio.ini (env esp32s3box); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-s3-box."
sources:
- field: '*'
  url: https://github.com/mathieucarbou/MycilaSafeBoot
  verified: '2026-12-31'
- field: flash.env
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L150
  verified: '2026-12-31'
- field: board
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L150
  verified: '2026-12-31'
- field: board
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/.github/workflows/build.yml
  verified: '2026-12-31'
---

# esp32-s3-box x mycilasafeboot

`mycilasafeboot` declares `esp32s3box` in its platformio.ini; that name resolves to the catalogued board `esp32-s3-box` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32s3box` — https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L150
- rank 3 ci: `esp32s3box` — https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/.github/workflows/build.yml
