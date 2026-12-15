---
id: xiao-esp32s3__rtnode-heltecv4
type: recipe
board: xiao-esp32s3
firmware: rtnode-heltecv4
status: unverified
chip_family: esp32-s3
flash:
  env: "seeed_xiao_esp32s3"
notes: "rtnode-heltecv4 names this board as seeed_xiao_esp32s3 in its platformio.ini (env seeed_xiao_esp32s3); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names xiao-esp32s3."
sources:
- field: '*'
  url: https://github.com/jrl290/RTNode-HeltecV4
  verified: '2026-12-14'
- field: flash.env
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L460
  verified: '2026-12-14'
- field: board
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L460
  verified: '2026-12-14'
---

# xiao-esp32s3 x rtnode-heltecv4

`rtnode-heltecv4` declares `seeed_xiao_esp32s3` in its platformio.ini; that name resolves to the catalogued board `xiao-esp32s3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `seeed_xiao_esp32s3` — https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L460
