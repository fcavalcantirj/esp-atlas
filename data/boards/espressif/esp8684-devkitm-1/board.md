---
id: esp8684-devkitm-1
type: board
brand: espressif
name: ESP8684-DevKitM-1
aka:
- ESP32-C2-DevKitM-1
soc: esp32-c2
flash_mb: 4
psram_mb: 0
form_factor: devkit
usb:
  connector: micro-usb
  bridge: cp2102n
extras:
- rgb-led
io:
  gpio_free: 12
  gpio_pins:
  - 0
  - 1
  - 2
  - 3
  - 4
  - 5
  - 6
  - 7
  - 8
  - 9
  - 10
  - 18
  - 19
  - 20
notes:
- Carries the ESP8684-MINI-1 module (PCB antenna); the user guide's ordering table
  lists ESP8684-DevKitM-1-H4X (ESP8684-MINI-1, 4 MB flash) and ESP8684-DevKitM-1-H4
  (NRND, ESP8684-MINI-1/1U, 4 MB flash), neither with PSRAM
- Single micro-USB port (power and communication via the on-board USB-to-UART bridge);
  the v1.1 schematic names the bridge CP2102N-A02-GQFN28
- v1.1 has an RGB LED with discrete inputs on GPIO0 (red), GPIO1 (green) and GPIO8
  (blue); the older v1.0 board had an addressable RGB LED on GPIO8. Both versions
  are on the market
- The pioarduino board definition esp32-c2-devkitm-1 (Espressif ESP32-C2-DevKitM-1)
  links to this board's user guide
- Dimensions only in a separate Dimensions PDF drawing (omitted)
- 'io.gpio_free=12 DERIVED, not quoted (SPEC-io-power.md §5.3). Headers J1+J3 break
  out 14 GPIO pads (from the user guide pin tables: J1 = GPIO 0-3,10; J3 = GPIO 4-9,18-20).
  Subtracting esp32-c2''s soc.reserved_pins that are exposed -- strapping {8,9} (2)
  -- gives 14 - 2 = 12. GPIO19/20 (U0RXD/U0TXD) and the LED pins GPIO0/1/8 are not
  subtracted. Math not vendor-stated; verify before treating as exact.'
download_mode:
  mode: manual
  steps: Holding down Boot and then pressing Reset initiates Firmware Download mode
    for downloading firmware through the serial port
getting_started: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
images:
  photo: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/_images/esp8684-devkitm-1-v1.1-isometric.png
  pinout: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/_images/esp8684-devkitm-1-pinout_v1.1.png
usb_serial: cp2102n
platformio_definitions:
- id: esp32-c2-devkitm-1
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: e90031dc102329f6e67c48e2ff8549a930d2f749e37f39f12c2c80dacce38be8
sources:
- field: '*'
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: notes
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide-v1.0.html
  verified: '2026-12-22'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/esp32-c2-devkitm-1.json
  verified: '2026-12-22'
- field: soc
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: flash_mb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: psram_mb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: usb.bridge
  url: https://dl.espressif.com/dl/schematics/esp8684-devkitm-1-schematics_V1.1.pdf
  verified: '2026-12-22'
- field: io.gpio_free
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: io.gpio_pins
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: download_mode
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: getting_started
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: images
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c2/esp8684-devkitm-1/user_guide.html
  verified: '2026-12-22'
- field: usb_serial
  url: https://dl.espressif.com/dl/schematics/esp8684-devkitm-1-schematics_V1.1.pdf
  verified: '2026-12-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/esp32-c2-devkitm-1.json
  verified: '2026-12-24'
---

# ESP8684-DevKitM-1

Entry-level ESP32-C2 (ESP8684) board on the ESP8684-MINI-1 module, with a single micro-USB CP2102N UART bridge and an RGB LED.
