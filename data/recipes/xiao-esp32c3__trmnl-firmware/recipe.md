---
id: xiao-esp32c3__trmnl-firmware
type: recipe
board: xiao-esp32c3
firmware: trmnl-firmware
status: unverified
chip_family: esp32-c3
flash:
  env: "seeed_xiao_esp32c3"
notes: "trmnl-firmware names this board as seeed_xiao_esp32c3 in its platformio.ini (env seeed_xiao_esp32c3); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names xiao-esp32c3."
sources:
- field: '*'
  url: https://github.com/usetrmnl/trmnl-firmware
  verified: '2026-12-15'
- field: flash.env
  url: https://github.com/usetrmnl/trmnl-firmware/blob/main/platformio.ini#L289
  verified: '2026-12-15'
- field: board
  url: https://github.com/usetrmnl/trmnl-firmware/blob/main/platformio.ini#L289
  verified: '2026-12-15'
---

# xiao-esp32c3 x trmnl-firmware

`trmnl-firmware` declares `seeed_xiao_esp32c3` in its platformio.ini; that name resolves to the catalogued board `xiao-esp32c3` (esp32-c3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `seeed_xiao_esp32c3` — https://github.com/usetrmnl/trmnl-firmware/blob/main/platformio.ini#L289
