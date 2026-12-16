---
id: xiao-esp32s3__esp32cam-onvif
type: recipe
board: xiao-esp32s3
firmware: esp32cam-onvif
status: unverified
chip_family: esp32-s3
flash:
  env: "seeed_xiao_esp32s3_sense"
notes: "esp32cam-onvif names this board as seeed_xiao_esp32s3 in its platformio.ini (env seeed_xiao_esp32s3_sense); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names xiao-esp32s3."
sources:
- field: '*'
  url: https://github.com/John-Varghese-EH/ESP32CAM-ONVIF
  verified: '2026-12-16'
- field: flash.env
  url: https://github.com/John-Varghese-EH/ESP32CAM-ONVIF/blob/main/platformio.ini#L61
  verified: '2026-12-16'
- field: board
  url: https://github.com/John-Varghese-EH/ESP32CAM-ONVIF/blob/main/platformio.ini#L61
  verified: '2026-12-16'
---

# xiao-esp32s3 x esp32cam-onvif

`esp32cam-onvif` declares `seeed_xiao_esp32s3` in its platformio.ini; that name resolves to the catalogued board `xiao-esp32s3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `seeed_xiao_esp32s3` — https://github.com/John-Varghese-EH/ESP32CAM-ONVIF/blob/main/platformio.ini#L61
