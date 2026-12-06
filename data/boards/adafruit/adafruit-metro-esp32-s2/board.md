---
id: adafruit-metro-esp32-s2
type: board
brand: adafruit
name: Adafruit Metro ESP32-S2
aka:
- adafruit_metro_esp32s2
soc: esp32-s2
flash_mb: 4
psram_mb: 2
form_factor: metro
price_tier: medium
dimensions_mm:
- 53.2
- 72
usb:
  connector: usb-c
  bridge: native
power:
  battery_connector: true
  charging: true
extras:
- rgb-led
- stemma-qt
notes:
- 4 MB flash, 2 MB PSRAM on the ESP32-S2.
- 'flash_mb=4 QUOTED: "4 MByte of Flash". psram_mb=2 QUOTED: "2 MByte of PSRAM".'
- 'dimensions_mm QUOTED: "53.2mm x 72mm / 2" x 2.8""; barrel-jack height 14.8 mm omitted
  (two-axis footprint recorded).'
- 'usb.connector=usb-c / bridge=native QUOTED: "USB type C" and "native USB". usb_serial
  omitted: esp32-s2 has USB-OTG only (no USB-Serial-JTAG peripheral).'
- 'power QUOTED: "Lipoly battery" connector and "Built-in battery charging when powered
  over DC or USB".'
- 'extras QUOTED: "status NeoPixel" and "STEMMA QT connector for I2C devices".'
- 'io omitted: the product page prints no explicit broken-out GPIO count.'
getting_started: https://learn.adafruit.com/adafruit-metro-esp32-s2
images:
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/102/126/medium800/adafruit_products_Adafruit_Metro_ESP32-S2_pinout.png?1620920038
download_mode:
  mode: manual
  steps: 'Entering the ROM bootloader is easy. Complete the following steps. Before
    you start, make sure your ESP32-S2/S3 is plugged into USB port to your computer
    using a data/sync cable. Charge-only cables will not work! Turn on the On/Off
    switch - check that you see the OK light on so you know the board is powered,
    a prerequisite! To enter the bootloader: Press and hold the BOOT/DFU button down.
    Don''t let go of it yet! Press and release the Reset button. You should still
    have the BOOT/DFU button pressed while you do this. Now you can release the BOOT/DFU
    button'
sources:
- field: '*'
  url: https://learn.adafruit.com/adafruit-metro-esp32-s2
  verified: '2026-09-11'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-11'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-metro-esp32-s2
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/102/126/medium800/adafruit_products_Adafruit_Metro_ESP32-S2_pinout.png?1620920038
  verified: '2026-09-30'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-metro-esp32-s2/factory-reset
  verified: '2026-12-06'
---

# Adafruit Metro ESP32-S2

Arduino-Uno-form-factor ESP32-S2 board with native USB-C, 4 MB flash / 2 MB PSRAM, LiPoly charging, and STEMMA QT.
