---
id: lilygo-t-display-s3__operation-phantom32
type: recipe
board: lilygo-t-display-s3
firmware: operation-phantom32
status: unverified
chip_family: esp32-s3
flash:
  env: "doom_tdisplay_s3"
notes: "operation-phantom32 names this board as lilygo-t-display-s3 in its platformio.ini (env doom_tdisplay_s3); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-display-s3."
sources:
- field: '*'
  url: https://github.com/MehaanM/Operation-Phantom32
  verified: '2026-12-11'
- field: flash.env
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L487
  verified: '2026-12-11'
- field: board
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L487
  verified: '2026-12-11'
---

# lilygo-t-display-s3 x operation-phantom32

`operation-phantom32` declares `lilygo-t-display-s3` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-display-s3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `lilygo-t-display-s3` — https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L487
