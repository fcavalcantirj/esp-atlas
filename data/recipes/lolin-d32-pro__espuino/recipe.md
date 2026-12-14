---
id: lolin-d32-pro__espuino
type: recipe
board: lolin-d32-pro
firmware: espuino
status: unverified
chip_family: esp32
notes: "espuino names this board as lolin_d32_pro in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lolin-d32-pro."
sources:
- field: '*'
  url: https://github.com/biologist79/ESPuino
  verified: '2026-12-14'
- field: board
  url: https://github.com/biologist79/espuino/blob/master/platformio.ini#L76
  verified: '2026-12-14'
---

# lolin-d32-pro x espuino

`espuino` declares `lolin_d32_pro` in its platformio.ini; that name resolves to the catalogued board `lolin-d32-pro` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `lolin_d32_pro` — https://github.com/biologist79/espuino/blob/master/platformio.ini#L76
