---
id: lolin-d32-pro__esp32-template
type: recipe
board: lolin-d32-pro
firmware: esp32-template
status: unverified
chip_family: esp32
flash:
  env: "lolin_d32_pro"
notes: "esp32-template names this board as lolin_d32_pro in its platformio.ini (env lolin_d32_pro); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lolin-d32-pro."
sources:
- field: '*'
  url: https://github.com/mcuw/ESP32-template
  verified: '2026-12-21'
- field: flash.env
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L80
  verified: '2026-12-21'
- field: board
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L80
  verified: '2026-12-21'
---

# lolin-d32-pro x esp32-template

`esp32-template` declares `lolin_d32_pro` in its platformio.ini; that name resolves to the catalogued board `lolin-d32-pro` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `lolin_d32_pro` — https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L80
