---
id: adafruit-huzzah32-esp32-feather__rtnode-heltecv4
type: recipe
board: adafruit-huzzah32-esp32-feather
firmware: rtnode-heltecv4
status: unverified
chip_family: esp32
flash:
  env: "featheresp32"
notes: "rtnode-heltecv4 names this board as featheresp32 in its platformio.ini (env featheresp32); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names adafruit-huzzah32-esp32-feather."
sources:
- field: '*'
  url: https://github.com/jrl290/RTNode-HeltecV4
  verified: '2026-12-14'
- field: flash.env
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L447
  verified: '2026-12-14'
- field: board
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L447
  verified: '2026-12-14'
---

# adafruit-huzzah32-esp32-feather x rtnode-heltecv4

`rtnode-heltecv4` declares `featheresp32` in its platformio.ini; that name resolves to the catalogued board `adafruit-huzzah32-esp32-feather` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `featheresp32` — https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L447
