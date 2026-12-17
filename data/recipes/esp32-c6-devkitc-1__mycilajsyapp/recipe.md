---
id: esp32-c6-devkitc-1__mycilajsyapp
type: recipe
board: esp32-c6-devkitc-1
firmware: mycilajsyapp
status: unverified
chip_family: esp32-c6
flash:
  env: "esp32-c6-devkitc-1"
notes: "mycilajsyapp names this board as esp32-c6-devkitc-1 in its platformio.ini (env esp32-c6-devkitc-1); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-c6-devkitc-1."
sources:
- field: '*'
  url: https://github.com/mathieucarbou/MycilaJSYApp
  verified: '2026-12-17'
- field: flash.env
  url: https://github.com/mathieucarbou/MycilaJSYApp/blob/main/platformio.ini#L113
  verified: '2026-12-17'
- field: board
  url: https://github.com/mathieucarbou/MycilaJSYApp/blob/main/platformio.ini#L113
  verified: '2026-12-17'
- field: board
  url: https://github.com/mathieucarbou/MycilaJSYApp/blob/main/.github/workflows/ci.yml
  verified: '2026-12-17'
---

# esp32-c6-devkitc-1 x mycilajsyapp

`mycilajsyapp` declares `esp32-c6-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `esp32-c6-devkitc-1` (esp32-c6). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-c6-devkitc-1` — https://github.com/mathieucarbou/MycilaJSYApp/blob/main/platformio.ini#L113
- rank 3 ci: `esp32-c6-devkitc-1` — https://github.com/mathieucarbou/MycilaJSYApp/blob/main/.github/workflows/ci.yml
