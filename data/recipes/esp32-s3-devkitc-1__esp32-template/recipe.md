---
id: esp32-s3-devkitc-1__esp32-template
type: recipe
board: esp32-s3-devkitc-1
firmware: esp32-template
status: unverified
chip_family: esp32-s3
flash:
  env: "esp32_s3_devkitc_1"
notes: "esp32-template names this board as esp32-s3-devkitc-1 in its platformio.ini (env esp32_s3_devkitc_1); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-s3-devkitc-1."
sources:
- field: '*'
  url: https://github.com/mcuw/ESP32-template
  verified: '2026-12-21'
- field: flash.env
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L173
  verified: '2026-12-21'
- field: board
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L173
  verified: '2026-12-21'
---

# esp32-s3-devkitc-1 x esp32-template

`esp32-template` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `esp32-s3-devkitc-1` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L173
