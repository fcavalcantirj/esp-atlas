---
id: esp32-s3-devkitc-1__espuino
type: recipe
board: esp32-s3-devkitc-1
firmware: espuino
status: unverified
chip_family: esp32-s3
flash:
  env: "esp32-s3-devkitc-1"
notes: "espuino names this board as esp32-s3-devkitc-1 in its platformio.ini (env esp32-s3-devkitc-1); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-s3-devkitc-1."
sources:
- field: '*'
  url: https://github.com/biologist79/ESPuino
  verified: '2026-12-14'
- field: flash.env
  url: https://github.com/biologist79/ESPuino/blob/master/platformio.ini#L145
  verified: '2026-12-14'
- field: board
  url: https://github.com/biologist79/ESPuino/blob/master/platformio.ini#L145
  verified: '2026-12-14'
---

# esp32-s3-devkitc-1 x espuino

`espuino` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `esp32-s3-devkitc-1` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/biologist79/ESPuino/blob/master/platformio.ini#L145
