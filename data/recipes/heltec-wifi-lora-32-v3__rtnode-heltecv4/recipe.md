---
id: heltec-wifi-lora-32-v3__rtnode-heltecv4
type: recipe
board: heltec-wifi-lora-32-v3
firmware: rtnode-heltecv4
status: unverified
chip_family: esp32-s3
flash:
  env: "heltec_wifi_lora_32_V3"
notes: "rtnode-heltecv4 names this board as heltec_wifi_lora_32_V3 in its platformio.ini (env heltec_wifi_lora_32_V3); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names heltec-wifi-lora-32-v3."
sources:
- field: '*'
  url: https://github.com/jrl290/RTNode-HeltecV4
  verified: '2026-12-14'
- field: flash.env
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L303
  verified: '2026-12-14'
- field: board
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L303
  verified: '2026-12-14'
- field: board
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L316
  verified: '2026-12-14'
---

# heltec-wifi-lora-32-v3 x rtnode-heltecv4

`rtnode-heltecv4` declares `heltec_wifi_lora_32_V3` in its platformio.ini; that name resolves to the catalogued board `heltec-wifi-lora-32-v3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `heltec_wifi_lora_32_V3` — https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L303
- rank 2 platformio: `heltec_wifi_lora_32_V3` — https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L316
