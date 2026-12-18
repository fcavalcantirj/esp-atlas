---
id: adafruit-qualia-esp32-s3
type: board
brand: adafruit
name: Adafruit Qualia ESP32-S3 for RGB-666 Displays
aka:
- adafruit_qualia_s3_rgb666
soc: esp32-s3
flash_mb: 16
psram_mb: 8
form_factor: qualia
price_tier: medium
usb:
  connector: usb-c
  bridge: native
usb_serial: native-usb-serial-jtag
extras:
- stemma-qt
notes:
- ESP32-S3 driver board for external 40-pin RGB-666 TTL displays (no onboard display).
- 'flash_mb=16 QUOTED: "16 MB of Flash". psram_mb=8 QUOTED: "8 MB of octal PSRAM".'
- 'soc=esp32-s3 / usb.connector=usb-c / bridge=native / usb_serial QUOTED: "Power
  and programming is provided over a USB C connector, wired to the S3''s native USB
  port."'
- 'display field omitted: Qualia drives external RGB-666 panels rather than an onboard
  display. QUOTED interface: "16 pins connected to the TFT for 5-6-5 RGB color, plus
  HSync, VSync, Data Enable and Pixel Clock" via a "40-pin RGB-666 connector".'
- 'extras QUOTED: stemma-qt "we provide a Stemma QT / Qwiic port". microSD not recorded
  as an onboard slot -- QUOTED only "enough to wire up an MMC in 1-wire SDIO mode"
  (a capability, not a fitted slot).'
- 'power omitted: no battery connector/charging stated. dimensions_mm omitted: not
  stated in mm. io omitted: no explicit broken-out GPIO count.'
getting_started: https://learn.adafruit.com/adafruit-qualia-esp32-s3-for-rgb666-displays
images:
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/124/795/original/circuitpython_Pinouts.jpg?1696267315
  photo: https://www.adafruit.com/images/480x360/5800-06.jpg
download_mode:
  mode: manual
  steps: 'Entering the ROM bootloader is easy. Complete the following steps. Before
    you start, make sure your ESP32-S2/S3 is plugged into USB port to your computer
    using a data/sync cable. Charge-only cables will not work! To enter the bootloader:
    Press and hold the BOOT/DFU button down. Don''t let go of it yet! Press and release
    the Reset button. You should still have the BOOT/DFU button pressed while you
    do this. Now you can release the BOOT/DFU button'
dimensions_mm:
- 57.3
- 44.4
- 7.1
platformio_definitions:
- id: adafruit_qualia_s3_rgb666
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 046f3dc80456ca2bc71ea88f87fedcc887d94de6d28156b61091cc3503926de7
- id: adafruit_qualia_s3_rgb666
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 52ebacaf29eb52b255018ac9a2610702f3e5e7a743436647d122266f3c5e2138
sources:
- field: '*'
  url: https://learn.adafruit.com/adafruit-qualia-esp32-s3-for-rgb666-displays
  verified: '2026-09-11'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-11'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-qualia-esp32-s3-for-rgb666-displays
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/124/795/original/circuitpython_Pinouts.jpg?1696267315
  verified: '2026-09-30'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-qualia-esp32-s3-for-rgb666-displays/factory-reset
  verified: '2026-12-07'
- field: dimensions_mm
  url: https://www.adafruit.com/product/5800
  verified: '2026-12-10'
- field: images
  url: https://www.adafruit.com/product/5800
  verified: '2026-12-10'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_qualia_s3_rgb666.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_qualia_s3_rgb666.json
  verified: '2026-12-18'
---

# Adafruit Qualia ESP32-S3 for RGB-666 Displays

ESP32-S3 driver board with native USB-C, 16 MB flash / 8 MB octal PSRAM, a 40-pin RGB-666 TTL display connector, and STEMMA QT.
