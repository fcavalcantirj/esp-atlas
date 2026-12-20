---
id: adafruit-huzzah32-esp32-feather__rtkbasestation
type: recipe
board: adafruit-huzzah32-esp32-feather
firmware: rtkbasestation
status: unverified
chip_family: esp32
notes: "rtkbasestation names this board as featheresp32 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names adafruit-huzzah32-esp32-feather."
sources:
- field: '*'
  url: https://github.com/jangleboom/RTKBaseStation
  verified: '2026-12-20'
- field: board
  url: https://github.com/jangleboom/rtkbasestation/blob/main/platformio.ini#L43
  verified: '2026-12-20'
---

# adafruit-huzzah32-esp32-feather x rtkbasestation

`rtkbasestation` declares `featheresp32` in its platformio.ini; that name resolves to the catalogued board `adafruit-huzzah32-esp32-feather` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `featheresp32` — https://github.com/jangleboom/rtkbasestation/blob/main/platformio.ini#L43
