---
id: xiao-esp32c5__signalsweep
type: recipe
board: xiao-esp32c5
firmware: signalsweep
status: unverified
chip_family: esp32-c5
notes: "signalsweep names this board as seeed-xiao-esp32-c5 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names xiao-esp32c5."
sources:
- field: '*'
  url: https://github.com/B0z0dcl0wn/SignalSweep
  verified: '2026-12-22'
- field: board
  url: https://github.com/b0z0dcl0wn/signalsweep/blob/main/firmware/platformio.ini#L109
  verified: '2026-12-22'
---

# xiao-esp32c5 x signalsweep

`signalsweep` declares `seeed-xiao-esp32-c5` in its platformio.ini; that name resolves to the catalogued board `xiao-esp32c5` (esp32-c5). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `seeed-xiao-esp32-c5` — https://github.com/b0z0dcl0wn/signalsweep/blob/main/firmware/platformio.ini#L109
