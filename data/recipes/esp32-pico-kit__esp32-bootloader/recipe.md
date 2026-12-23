---
id: esp32-pico-kit__esp32-bootloader
type: recipe
board: esp32-pico-kit
firmware: esp32-bootloader
status: unverified
chip_family: esp32
notes: "esp32-bootloader names this board as pico32 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-pico-kit."
sources:
- field: '*'
  url: https://github.com/ESP-WORKS/ESP32_Bootloader
  verified: '2026-12-23'
- field: board
  url: https://github.com/esp-works/esp32_bootloader/blob/main/platformio.ini#L14
  verified: '2026-12-23'
---

# esp32-pico-kit x esp32-bootloader

`esp32-bootloader` declares `pico32` in its platformio.ini; that name resolves to the catalogued board `esp32-pico-kit` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `pico32` — https://github.com/esp-works/esp32_bootloader/blob/main/platformio.ini#L14
