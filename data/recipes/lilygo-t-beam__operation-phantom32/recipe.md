---
id: lilygo-t-beam__operation-phantom32
type: recipe
board: lilygo-t-beam
firmware: operation-phantom32
status: unverified
chip_family: esp32
flash:
  env: "doom_ttgo_tbeam"
notes: "operation-phantom32 names this board as ttgo-t-beam in its platformio.ini (env doom_ttgo_tbeam); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-beam."
sources:
- field: '*'
  url: https://github.com/MehaanM/Operation-Phantom32
  verified: '2026-12-11'
- field: flash.env
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L283
  verified: '2026-12-11'
- field: board
  url: https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L283
  verified: '2026-12-11'
---

# lilygo-t-beam x operation-phantom32

`operation-phantom32` declares `ttgo-t-beam` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-beam` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `ttgo-t-beam` — https://github.com/MehaanM/Operation-Phantom32/blob/main/platformio.ini#L283
