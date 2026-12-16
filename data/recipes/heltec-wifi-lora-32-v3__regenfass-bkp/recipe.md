---
id: heltec-wifi-lora-32-v3__regenfass-bkp
type: recipe
board: heltec-wifi-lora-32-v3
firmware: regenfass-bkp
status: unverified
chip_family: esp32-s3
notes: "regenfass-bkp names this board as heltec_wifi_lora_32_v3 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names heltec-wifi-lora-32-v3."
sources:
- field: '*'
  url: https://github.com/ttnleipzig/regenfass-bkp
  verified: '2026-12-16'
- field: board
  url: https://github.com/ttnleipzig/regenfass-bkp/blob/main/platformio.ini#L40
  verified: '2026-12-16'
---

# heltec-wifi-lora-32-v3 x regenfass-bkp

`regenfass-bkp` declares `heltec_wifi_lora_32_v3` in its platformio.ini; that name resolves to the catalogued board `heltec-wifi-lora-32-v3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `heltec_wifi_lora_32_v3` — https://github.com/ttnleipzig/regenfass-bkp/blob/main/platformio.ini#L40
