---
id: esp32-c5-devkitc-1__trmnl-firmware
type: recipe
board: esp32-c5-devkitc-1
firmware: trmnl-firmware
status: unverified
chip_family: esp32-c5
flash:
  env: "esp32-c5-devkitc-1"
notes: "trmnl-firmware names this board as esp32-c5-devkitc-1 in its platformio.ini (env esp32-c5-devkitc-1); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-c5-devkitc-1."
sources:
- field: '*'
  url: https://github.com/usetrmnl/trmnl-firmware
  verified: '2026-12-15'
- field: flash.env
  url: https://github.com/usetrmnl/trmnl-firmware/blob/main/platformio.ini#L953
  verified: '2026-12-15'
- field: board
  url: https://github.com/usetrmnl/trmnl-firmware/blob/main/platformio.ini#L953
  verified: '2026-12-15'
---

# esp32-c5-devkitc-1 x trmnl-firmware

`trmnl-firmware` declares `esp32-c5-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `esp32-c5-devkitc-1` (esp32-c5). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-c5-devkitc-1` — https://github.com/usetrmnl/trmnl-firmware/blob/main/platformio.ini#L953
