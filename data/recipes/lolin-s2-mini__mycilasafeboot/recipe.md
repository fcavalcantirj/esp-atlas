---
id: lolin-s2-mini__mycilasafeboot
type: recipe
board: lolin-s2-mini
firmware: mycilasafeboot
status: unverified
chip_family: esp32-s2
flash:
  env: "lolin_s2_mini"
notes: "mycilasafeboot names this board as lolin_s2_mini in its platformio.ini (env lolin_s2_mini); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lolin-s2-mini."
sources:
- field: '*'
  url: https://github.com/mathieucarbou/MycilaSafeBoot
  verified: '2026-12-17'
- field: flash.env
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L173
  verified: '2026-12-17'
- field: board
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L173
  verified: '2026-12-17'
- field: board
  url: https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/.github/workflows/build.yml
  verified: '2026-12-17'
---

# lolin-s2-mini x mycilasafeboot

`mycilasafeboot` declares `lolin_s2_mini` in its platformio.ini; that name resolves to the catalogued board `lolin-s2-mini` (esp32-s2). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `lolin_s2_mini` — https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/platformio.ini#L173
- rank 3 ci: `lolin_s2_mini` — https://github.com/mathieucarbou/MycilaSafeBoot/blob/main/.github/workflows/build.yml
