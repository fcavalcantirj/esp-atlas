---
id: esp32-c3-devkitc-02__mycilajsyapp
type: recipe
board: esp32-c3-devkitc-02
firmware: mycilajsyapp
status: unverified
chip_family: esp32-c3
flash:
  env: "esp32-c3-devkitc-02"
notes: "mycilajsyapp names this board as esp32-c3-devkitc-02 in its platformio.ini (env esp32-c3-devkitc-02); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-c3-devkitc-02."
sources:
- field: '*'
  url: https://github.com/mathieucarbou/MycilaJSYApp
  verified: '2026-12-17'
- field: flash.env
  url: https://github.com/mathieucarbou/MycilaJSYApp/blob/main/platformio.ini#L106
  verified: '2026-12-17'
- field: board
  url: https://github.com/mathieucarbou/MycilaJSYApp/blob/main/platformio.ini#L106
  verified: '2026-12-17'
- field: board
  url: https://github.com/mathieucarbou/MycilaJSYApp/blob/main/.github/workflows/ci.yml
  verified: '2026-12-17'
---

# esp32-c3-devkitc-02 x mycilajsyapp

`mycilajsyapp` declares `esp32-c3-devkitc-02` in its platformio.ini; that name resolves to the catalogued board `esp32-c3-devkitc-02` (esp32-c3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-c3-devkitc-02` — https://github.com/mathieucarbou/MycilaJSYApp/blob/main/platformio.ini#L106
- rank 3 ci: `esp32-c3-devkitc-02` — https://github.com/mathieucarbou/MycilaJSYApp/blob/main/.github/workflows/ci.yml
