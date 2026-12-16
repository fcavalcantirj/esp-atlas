---
id: xiao-esp32c6__xiao-esp32c6-sketches
type: recipe
board: xiao-esp32c6
firmware: xiao-esp32c6-sketches
status: unverified
chip_family: esp32-c6
notes: "xiao-esp32c6-sketches names this board as seeed_xiao_esp32c6 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names xiao-esp32c6."
sources:
- field: '*'
  url: https://github.com/sigmdel/xiao_esp32c6_sketches
  verified: '2026-12-16'
- field: board
  url: https://github.com/sigmdel/xiao_esp32c6_sketches/blob/main/00_sys_info/platformio.ini#L28
  verified: '2026-12-16'
---

# xiao-esp32c6 x xiao-esp32c6-sketches

`xiao-esp32c6-sketches` declares `seeed_xiao_esp32c6` in its platformio.ini; that name resolves to the catalogued board `xiao-esp32c6` (esp32-c6). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `seeed_xiao_esp32c6` — https://github.com/sigmdel/xiao_esp32c6_sketches/blob/main/00_sys_info/platformio.ini#L28
