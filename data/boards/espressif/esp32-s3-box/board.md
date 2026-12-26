---
id: esp32-s3-box
type: board
brand: espressif
name: ESP32-S3-BOX
aka:
- Espressif ESP32-S3-Box
module: esp32-s3-wroom-1
flash_mb: 16
psram_mb: 8
form_factor: devkit
dimensions_mm:
- 66.1
- 61.2
- 17.6
usb:
  connector: usb-c
  bridge: native
display: 2.4in 240x320 SPI LCD (ILI9342C driver IC), capacitive touch, 10 touch points
extras:
- touch
- mic
- speaker
- imu
- audio-codec-es8311
notes:
- 'Hardware documented: the original ESP32-S3-BOX, whose published source files are
  the mainboard v2.5 and sub-board v2.2; the esp-box README lists it as End of Life
  and links its user guide at tag v0.5.0, whose firmware the update guide says is only
  applicable to ESP32-S3-BOX and ESP32-S3-BOX-Lite'
- 'Distinct siblings, not this record: ESP32-S3-BOX-Lite (its own hardware overview,
  specification table and mainboard v1.1 schematic; no Dock in its kit) and
  ESP32-S3-BOX-3 / ESP32-S3-BOX-3B (the active successor, with its own hardware overview)'
- 'The mainboard schematic places an ESP32-S3-WROOM-1 module (U4) and routes USB D- and
  D+ to GPIO19 and GPIO20, the ESP32-S3''s own USB; Espressif''s launch news states
  "16MB of QSPI flash and 8MB of Octal PSRAM"'
- 'One USB Type-C port for 5 V power input, USB download, USB JTAG debug and general USB
  functions; the news page says it provides "serial and JTAG debugging, as well as a
  programming interface; all through the same connector"'
- 'Two Pmod-compatible headers, each 8 IO with a 3.3 V power output (GPIO, I2C, SPI,
  UART, RMT, LEDC and more)'
- 'Audio: dual microphone through an ES7210 ADC with a mute button; speaker driven by
  an ES8311 codec and an NS4150 amplifier'
- 'IMU: ICM-42607-P 3-axis gyroscope and 3-axis accelerometer'
- 'Power: USB-C 5 V - 2.0 A input; the specification table lists no battery (N/A)'
- 'The kit adds an RGB LED module with Dupont wires and the Dock, a stand for the main
  unit'
- 'dimensions_mm is the outline of the unit as the specification table states it, not
  a bare PCB size'
download_mode:
  mode: manual
  steps: If the downloading through USB fails, hold down the Boot button and then press
    the Reset button to initiate Firmware Download mode manually
  note: The board updates firmware through USB over a USB Type-C cable (USB-Serial-JTAG);
    the Boot/Reset sequence is the fallback, and Reset must be pressed after flashing
    to run the new firmware
usb_serial: native-usb-serial-jtag
getting_started: https://github.com/espressif/esp-box/blob/v0.5.0/docs/getting_started.md
images:
  photo: https://raw.githubusercontent.com/espressif/esp-box/v0.5.0/docs/_static/esp32_s3_box.png
sources:
- field: '*'
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/_static/_table/specs_for_box.md
  verified: '2026-12-26'
- field: '*'
  url: https://www.espressif.com/en/news/ESP32-S3-BOX
  verified: '2026-12-26'
- field: module
  url: https://github.com/espressif/esp-box/blob/v0.5.0/hardware/esp32_s3_box_v2.5/schematic/SCH_ESP32-S3-BOX_V2.5_20211011.pdf
  verified: '2026-12-26'
- field: flash_mb
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/_static/_table/specs_for_box.md
  verified: '2026-12-26'
- field: flash_mb
  url: https://www.espressif.com/en/news/ESP32-S3-BOX
  verified: '2026-12-26'
- field: psram_mb
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/_static/_table/specs_for_box.md
  verified: '2026-12-26'
- field: psram_mb
  url: https://www.espressif.com/en/news/ESP32-S3-BOX
  verified: '2026-12-26'
- field: dimensions_mm
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/_static/_table/specs_for_box.md
  verified: '2026-12-26'
- field: usb
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/_static/_table/ports.md
  verified: '2026-12-26'
- field: usb
  url: https://github.com/espressif/esp-box/blob/v0.5.0/hardware/esp32_s3_box_v2.5/schematic/SCH_ESP32-S3-BOX_V2.5_20211011.pdf
  verified: '2026-12-26'
- field: display
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/_static/_table/specs_for_box.md
  verified: '2026-12-26'
- field: extras
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/_static/_table/specs_for_box.md
  verified: '2026-12-26'
- field: notes
  url: https://github.com/espressif/esp-box/blob/v0.5.0/README.md
  verified: '2026-12-26'
- field: notes
  url: https://github.com/espressif/esp-box/blob/master/README.md
  verified: '2026-12-26'
- field: notes
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/hardware_overview/esp32_s3_box/hardware_overview_for_box.md
  verified: '2026-12-26'
- field: notes
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/_static/_table/ports.md
  verified: '2026-12-26'
- field: notes
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/getting_started.md
  verified: '2026-12-26'
- field: notes
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/firmware_update.md
  verified: '2026-12-26'
- field: notes
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/hardware_overview/esp32_s3_box_lite/hardware_overview_for_lite.md
  verified: '2026-12-26'
- field: notes
  url: https://github.com/espressif/esp-box/blob/v0.5.0/hardware/esp32_s3_box_v2.5/schematic/SCH_ESP32-S3-BOX_V2.5_20211011.pdf
  verified: '2026-12-26'
- field: notes
  url: https://www.espressif.com/en/news/ESP32-S3-BOX
  verified: '2026-12-26'
- field: download_mode
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/firmware_update.md
  verified: '2026-12-26'
- field: usb_serial
  url: https://github.com/espressif/esp-box/blob/v0.5.0/docs/firmware_update.md
  verified: '2026-12-26'
- field: getting_started
  url: https://github.com/espressif/esp-box/blob/master/README.md
  verified: '2026-12-26'
- field: images
  url: https://github.com/espressif/esp-box/blob/v0.5.0/README.md
  verified: '2026-12-26'
---

# ESP32-S3-BOX

Espressif's original AI voice development kit (End of Life): an ESP32-S3-WROOM-1 module with 16 MB
flash and 8 MB Octal PSRAM in a 66.1 x 61.2 x 17.6 mm enclosure, a 2.4-inch 240x320 capacitive touch
LCD, dual microphones, a speaker, an ICM-42607-P IMU, two Pmod-compatible headers and one USB Type-C
port for power, flashing and USB Serial/JTAG debugging.
