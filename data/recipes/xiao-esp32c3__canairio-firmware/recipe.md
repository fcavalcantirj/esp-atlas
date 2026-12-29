---
id: xiao-esp32c3__canairio-firmware
type: recipe
board: xiao-esp32c3
firmware: canairio-firmware
status: unverified
chip_family: esp32-c3
flash:
  env: "ESP32C3SEEDX"
notes: "canairio-firmware names this board as seeed_xiao_esp32c3 in its platformio.ini (env ESP32C3SEEDX); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names xiao-esp32c3."
sources:
- field: '*'
  url: https://github.com/kike-canaries/canairio_firmware
  verified: '2026-12-29'
- field: flash.env
  url: https://github.com/kike-canaries/canairio_firmware/blob/master/platformio.ini#L195
  verified: '2026-12-29'
- field: board
  url: https://github.com/kike-canaries/canairio_firmware/blob/master/platformio.ini#L195
  verified: '2026-12-29'
---

# xiao-esp32c3 x canairio-firmware

`canairio-firmware` declares `seeed_xiao_esp32c3` in its platformio.ini; that name resolves to the catalogued board `xiao-esp32c3` (esp32-c3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `seeed_xiao_esp32c3` — https://github.com/kike-canaries/canairio_firmware/blob/master/platformio.ini#L195
