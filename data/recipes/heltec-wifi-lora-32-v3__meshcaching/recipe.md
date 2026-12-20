---
id: heltec-wifi-lora-32-v3__meshcaching
type: recipe
board: heltec-wifi-lora-32-v3
firmware: meshcaching
status: unverified
chip_family: esp32-s3
flash:
  env: "heltec_v3"
notes: "meshcaching names this board as heltec_wifi_lora_32_V3 in its platformio.ini (env heltec_v3); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names heltec-wifi-lora-32-v3."
sources:
- field: '*'
  url: https://github.com/tutoduino/meshcaching
  verified: '2026-12-20'
- field: flash.env
  url: https://github.com/tutoduino/meshcaching/blob/main/platformio.ini#L76
  verified: '2026-12-20'
- field: board
  url: https://github.com/tutoduino/meshcaching/blob/main/platformio.ini#L76
  verified: '2026-12-20'
---

# heltec-wifi-lora-32-v3 x meshcaching

`meshcaching` declares `heltec_wifi_lora_32_V3` in its platformio.ini; that name resolves to the catalogued board `heltec-wifi-lora-32-v3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `heltec_wifi_lora_32_V3` — https://github.com/tutoduino/meshcaching/blob/main/platformio.ini#L76
