---
id: freenove-esp32-s3-wroom-n8r8
type: board
brand: freenove
name: ESP32-S3 WROOM N8R8
aka:
- freenove-esp32-s3-n8r8
- freenove_esp32_s3_wroom
module: esp32-s3-wroom-1
soc: esp32-s3
flash_mb: 8
psram_mb: 8
form_factor: devkit
usb:
  bridge: ch343
usb_serial: ch343
extras:
- sd-card
notes:
- The board shipped in Freenove's ESP32-S3 WROOM kits (FNK0085). Freenove's Preface says
  "the ESP32-S3 WROOM is designed based on the PCB on-board antenna-packaged ESP32-S3-WROOM-1
  module" and lists "the N8R8 (8MB Flash + 8MB PSRAM) version with a black PCB"
- Not the red-PCB N16R8 version, a separate board option; Freenove says "The only difference
  between these two boards lies in their built-in Flash storage capacity"
- '"ESP32-S3 WROOM uses CH343 to download codes". The USB chapter says "our development board
  includes two USB interfaces: USB-OTG and USB-UART"; USB-UART goes through the on-board
  USB-to-TTL circuit to the module''s serial pins (TX: GPIO43 and RX: GPIO44), USB-OTG goes
  straight to the module''s USB pins (USB_D-: GPIO19 and USB_D+: GPIO20)'
- '"When we use the OPI PSRAM, please note that the GPIO35-GPIO37 on the ESP32-S3-WROOM board
  will not be available for other purposes"'
- '"An SDcard slot is integrated on the back of the ESP32-S3-WROOM board", driven by GPIO38-GPIO40
  as a 1-bit SDMMC bus'
- 'Onboard resources per the Preface: GPIO pins, LED indicator, camera interface, reset
  button and boot mode selection button, USB port'
- The USB connector type, download-mode procedure and dimensions are not stated in Freenove's
  text (omitted)
- aka "freenove-esp32-s3-n8r8" and "freenove_esp32_s3_wroom" are the two board ids for this
  board in the pioarduino PlatformIO platform, both named "Freenove ESP32-S3 WROOM N8R8 (8MB
  Flash / 8MB PSRAM)"
getting_started: https://docs.freenove.com/projects/fnk0085/en/latest/
images:
  photo: https://raw.githubusercontent.com/Freenove/Freenove_ESP32_S3_WROOM_Board/main/Board.jpg
  pinout: https://raw.githubusercontent.com/Freenove/Freenove_ESP32_S3_WROOM_Board/main/ESP32S3_Pinout.png
sources:
- field: '*'
  url: https://github.com/Freenove/Freenove_ESP32_S3_WROOM_Board
  verified: '2026-12-29'
- field: module
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/Preface.html
  verified: '2026-12-29'
- field: soc
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/Preface.html
  verified: '2026-12-29'
- field: flash_mb
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/Preface.html
  verified: '2026-12-29'
- field: psram_mb
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/Preface.html
  verified: '2026-12-29'
- field: usb.bridge
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/Preface.html
  verified: '2026-12-29'
- field: usb_serial
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/Preface.html
  verified: '2026-12-29'
- field: extras
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/Preface.html
  verified: '2026-12-29'
- field: notes
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/Preface.html
  verified: '2026-12-29'
- field: notes
  url: https://docs.freenove.com/projects/fnk0085/en/latest/fnk0085/codes/C/35_USB.html
  verified: '2026-12-29'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/freenove-esp32-s3-n8r8.json
  verified: '2026-12-29'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/freenove_esp32_s3_wroom.json
  verified: '2026-12-29'
- field: getting_started
  url: https://docs.freenove.com/projects/fnk0085/en/latest/
  verified: '2026-12-29'
- field: images.photo
  url: https://raw.githubusercontent.com/Freenove/Freenove_ESP32_S3_WROOM_Board/main/Board.jpg
  verified: '2026-12-29'
- field: images.pinout
  url: https://raw.githubusercontent.com/Freenove/Freenove_ESP32_S3_WROOM_Board/main/ESP32S3_Pinout.png
  verified: '2026-12-29'
---

# Freenove ESP32-S3 WROOM N8R8

Freenove's black-PCB ESP32-S3 development board built on the PCB-antenna ESP32-S3-WROOM-1
module with 8 MB flash and 8 MB PSRAM, a CH343 USB-UART port plus a native USB-OTG port, a
camera interface and an SD card slot on the back. It is the board inside Freenove's ESP32-S3
WROOM kits (FNK0085).
