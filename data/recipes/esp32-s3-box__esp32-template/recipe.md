---
id: esp32-s3-box__esp32-template
type: recipe
board: esp32-s3-box
firmware: esp32-template
status: unverified
chip_family: esp32-s3
flash:
  env: "esp32s3box"
notes: "esp32-template names this board as esp32s3box in its platformio.ini (env esp32s3box); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-s3-box."
sources:
- field: '*'
  url: https://github.com/mcuw/ESP32-template
  verified: '2026-12-28'
- field: flash.env
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L165
  verified: '2026-12-28'
- field: board
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L165
  verified: '2026-12-28'
---

# esp32-s3-box x esp32-template

`esp32-template` declares `esp32s3box` in its platformio.ini; that name resolves to the catalogued board `esp32-s3-box` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32s3box` — https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L165
