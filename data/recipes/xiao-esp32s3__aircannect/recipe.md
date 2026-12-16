---
id: xiao-esp32s3__aircannect
type: recipe
board: xiao-esp32s3
firmware: aircannect
status: unverified
chip_family: esp32-s3
notes: "aircannect names this board as seeed_xiao_esp32s3 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names xiao-esp32s3."
sources:
- field: '*'
  url: https://github.com/m-kozlowski/aircannect
  verified: '2026-12-16'
- field: board
  url: https://github.com/m-kozlowski/aircannect/blob/master/platformio.ini#L125
  verified: '2026-12-16'
---

# xiao-esp32s3 x aircannect

`aircannect` declares `seeed_xiao_esp32s3` in its platformio.ini; that name resolves to the catalogued board `xiao-esp32s3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `seeed_xiao_esp32s3` — https://github.com/m-kozlowski/aircannect/blob/master/platformio.ini#L125
