---
id: heltec-wifi-lora-32-v4__rtnode-heltecv4
type: recipe
board: heltec-wifi-lora-32-v4
firmware: rtnode-heltecv4
status: unverified
chip_family: esp32-s3
flash:
  env: "heltec_wifi_lora_32_V4"
notes: "rtnode-heltecv4 names this board as esp32-s3-devkitc-1 in its platformio.ini (env heltec_wifi_lora_32_V4); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names heltec-wifi-lora-32-v4."
sources:
- field: '*'
  url: https://github.com/jrl290/RTNode-HeltecV4
  verified: '2026-12-14'
- field: flash.env
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L353
  verified: '2026-12-14'
- field: board
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L353
  verified: '2026-12-14'
---

# heltec-wifi-lora-32-v4 x rtnode-heltecv4

`rtnode-heltecv4` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `heltec-wifi-lora-32-v4` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L353
