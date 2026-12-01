---
id: esp32-doit-devkit-v1
type: board
brand: doit
name: DOIT ESP32 DEVKIT V1
aka:
- ESP32 DEVKIT V1
- esp32doit-devkit-v1
soc: esp32
flash_mb: 4
form_factor: devkit
price_tier: cheap
notes:
- Flash quoted from the PlatformIO board page ("4MB"); the on-board module is printed only "ESP-32" on the unit we hold, so the module id is omitted, not guessed
- The USB-to-UART bridge is not named by the cited sources (omitted); PSRAM is not stated (omitted)
- Pinout and dimensions are not published by a source we can cite (omitted)
sources:
- field: '*'
  url: https://docs.platformio.org/en/latest/boards/espressif32/esp32doit-devkit-v1.html
  verified: '2026-11-30'
- field: name
  url: https://docs.platformio.org/en/latest/boards/espressif32/esp32doit-devkit-v1.html
  verified: '2026-11-30'
- field: flash_mb
  url: https://docs.platformio.org/en/latest/boards/espressif32/esp32doit-devkit-v1.html
  verified: '2026-11-30'
- field: soc
  url: https://raw.githubusercontent.com/platformio/platform-espressif32/develop/boards/esp32doit-devkit-v1.json
  verified: '2026-11-30'
---

# DOIT ESP32 DEVKIT V1

The ESP32 development board PlatformIO lists as DOIT ESP32 DEVKIT V1 (board id `esp32doit-devkit-v1`), with 4 MB of flash. Its pin header, USB bridge and module are not stated by a source we can cite, so they are omitted here.
