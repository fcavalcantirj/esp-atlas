---
id: m5cardputer-adv__pisces-moon-os
type: recipe
board: m5cardputer-adv
firmware: pisces-moon-os
status: unverified
chip_family: esp32-s3
flash:
  env: "cardputer_adv"
notes: "pisces-moon-os names this board as esp32-s3-devkitc-1 in its platformio.ini (env cardputer_adv); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer-adv."
sources:
- field: '*'
  url: https://github.com/FluidFortune/pisces-moon-os
  verified: '2026-11-30'
- field: flash.env
  url: https://github.com/FluidFortune/pisces-moon-os/blob/main/platformio.ini#L43
  verified: '2026-11-30'
- field: board
  url: https://github.com/FluidFortune/pisces-moon-os/blob/main/platformio.ini#L43
  verified: '2026-11-30'
---

# m5cardputer-adv x pisces-moon-os

`pisces-moon-os` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/FluidFortune/pisces-moon-os/blob/main/platformio.ini#L43
