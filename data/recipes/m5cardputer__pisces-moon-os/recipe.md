---
id: m5cardputer__pisces-moon-os
type: recipe
board: m5cardputer
firmware: pisces-moon-os
status: unverified
chip_family: esp32-s3
notes: "pisces-moon-os names this board as Cardputer in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer."
sources:
- field: '*'
  url: https://github.com/FluidFortune/pisces-moon-os
  verified: '2026-11-30'
- field: board
  url: https://github.com/FluidFortune/pisces-moon-os/blob/main/platformio.ini#L43
  verified: '2026-11-30'
---

# m5cardputer x pisces-moon-os

`pisces-moon-os` declares `Cardputer` in its platformio.ini; that name resolves to the catalogued board `m5cardputer` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `Cardputer` — https://github.com/FluidFortune/pisces-moon-os/blob/main/platformio.ini#L43
