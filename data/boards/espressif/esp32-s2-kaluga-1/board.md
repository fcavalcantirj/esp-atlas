---
id: esp32-s2-kaluga-1
type: board
brand: espressif
name: ESP32-S2-Kaluga-1
aka:
- ESP32-S2-Kaluga-1 Kit
soc: esp32-s2
form_factor: devkit
usb:
  connector: micro-usb
  bridge: ft2232
power:
  battery_connector: true
extras:
- rgb-led
notes:
- 'Board version documented: v1.3 (the older v1.2, the initial release, has its own
  user guide); Espressif lists the kit under its EOL (End of Life) boards'
- Main board of the ESP32-S2-Kaluga-1 Kit; it carries the ESP32-S2-WROVER module and
  the connectors for the kit's extension boards (ESP-LyraT-8311A audio player, ESP-LyraP-TouchA
  touch panel, ESP-LyraP-LCD32 3.2-inch LCD, ESP-LyraP-CAM camera board), which are
  not described in this record
- No ESP32-S2-WROVER module record exists yet, so the board references the esp32-s2
  SoC; module flash/PSRAM are omitted rather than restated
- Two Micro-USB ports, a USB Power Port and a USB-UART/JTAG Port; the FT2232 bridge
  provides UART and JTAG over the latter, with a JTAG Switch to connect ESP32-S2 to
  the FT2232
- Programmable RGB LED on GPIO45, usable only with the RGB Jumper fitted
- Touch Switch in OFF position routes GPIO1 to GPIO14 to the touch sensors; switch
  ON to use them for other purposes
- Power options per the user guide - Micro USB port (default), external battery via
  the 2-pin battery connector, 5V and GND header pins, 3V3 and GND header pins; a
  Power Switch must be ON to power the system
- All extension boards share IO39, IO40, IO41 and IO42 with the JTAG interface, so
  plugging in an extension board may disturb JTAG debugging
- Dimensions not stated in the user guide (omitted)
download_mode:
  mode: manual
  steps: Holding down Boot and then pressing Reset initiates Firmware Download mode
    for downloading firmware through the serial port
usb_serial: other
getting_started: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
images:
  photo: https://dl.espressif.com/dl/schematics/pictures/esp32s2-kaluga-1-v1.3-3d.png
sources:
- field: '*'
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
  verified: '2026-12-25'
- field: usb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
  verified: '2026-12-25'
- field: power
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
  verified: '2026-12-25'
- field: extras
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
  verified: '2026-12-25'
- field: download_mode
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
  verified: '2026-12-25'
- field: usb_serial
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
  verified: '2026-12-25'
- field: getting_started
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
  verified: '2026-12-25'
- field: images
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s2/esp32-s2-kaluga-1/user_guide.html
  verified: '2026-12-25'
---

# ESP32-S2-Kaluga-1

Main board of Espressif's ESP32-S2-Kaluga-1 human-computer-interaction kit (v1.3, EOL): an ESP32-S2-WROVER module with an FT2232 USB-to-UART/JTAG bridge, two Micro-USB ports, a GPIO45 RGB LED and connectors for the kit's audio, touch, LCD and camera extension boards.
