---
id: adafruit-qt-py-esp32-s3-n4r2
type: board
brand: adafruit
name: Adafruit QT Py S3 with 2MB PSRAM WiFi Dev Board with STEMMA QT (4MB Flash 2MB
  PSRAM)
aka:
- adafruit_qtpy_esp32s3_n4r2
soc: esp32-s3
flash_mb: 4
psram_mb: 2
form_factor: qt-py
price_tier: cheap
dimensions_mm:
- 21.7
- 17.8
usb:
  connector: usb-c
  bridge: native
usb_serial: native-usb-serial-jtag
extras:
- rgb-led
- stemma-qt
io:
  gpio_exposed: 11
  power_out:
    rail_v:
    - 3.3
    rail_ma_max: 600
notes:
- 4 MB flash / 2 MB PSRAM (this product, 5700); the 8 MB flash / no PSRAM sibling
  is product 5426, catalogued as adafruit-qt-py-esp32-s3
- 'flash_mb=4 / psram_mb=2 QUOTED: product page states "4MB Flash, 512KB SRAM, 2MB
  PSRAM"; the pinouts page tells the variants apart by the chip marking: "FH4R2, then
  it is the 4MB Flash/2MB PSRAM version".'
- 'dimensions_mm QUOTED: "Product Dimensions: 21.7mm x 17.8mm x 5.7mm" (height 5.7
  mm omitted; two-axis footprint recorded).'
- 'usb.bridge=native / usb_serial QUOTED: "Native USB means it can act like a keyboard
  or a disk drive, and no external USB-to-Serial converter required."; esp32-s3 exposes
  native USB-Serial-JTAG.'
- 'power omitted: the board has battery pads, not a connector, and no charger is stated.
  QUOTED: "Battery input pads on underside with diode protection for external battery
  packs up to 6V input".'
- 'io.gpio_exposed=11 QUOTED: product page states "13 GPIO pins: 11 on breakout pads,
  2 more on QT connector" -- 11 pads recorded (gpio_free omitted, not vendor-printed).'
- 'io.power_out QUOTED: pinouts page states "These pins are the output from the 3.3V
  regulator, they can supply 600mA peak."'
- 'extras QUOTED: "Built-in RGB NeoPixel LED with power control" and "STEMMA QT connectors
  for the I2C bus".'
- 'CircuitPython BLE: the guide states "there is not currently room for BLE on the
  4MB flash board"; BLE is usable from Arduino or ESP-IDF.'
getting_started: https://learn.adafruit.com/adafruit-qt-py-esp32-s3
images:
  photo: https://cdn-shop.adafruit.com/480x360/5700-06.jpg
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/117/412/medium800/adafruit_products_Adafruit_QT_Py_ESP32-S3_Pinout_updated.png?1673269364
download_mode:
  mode: manual
  steps: 'Entering the ROM bootloader is easy. Complete the following steps. Before
    you start, make sure your ESP32-S2/S3 is plugged into USB port to your computer
    using a data/sync cable. Charge-only cables will not work! To enter the bootloader:
    Press and hold the BOOT/DFU button down. Don''t let go of it yet! Press and release
    the Reset button. You should still have the BOOT/DFU button pressed while you
    do this. Now you can release the BOOT/DFU button'
platformio_definitions:
- id: adafruit_qtpy_esp32s3_n4r2
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: f23e87523c91b596a697fcd7a8ed74246f029472b33fcaead0461e811d6ea2f9
- id: adafruit_qtpy_esp32s3_n4r2
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 5885b4c358f84c12b1b5d3ee487803dbd3100ae228c205fc1f9821637eb71f87
sources:
- field: '*'
  url: https://www.adafruit.com/product/5700
  verified: '2026-12-14'
- field: flash_mb
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3/pinouts
  verified: '2026-12-14'
- field: io.gpio_exposed
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3/pinouts
  verified: '2026-12-14'
- field: io.power_out
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3/pinouts
  verified: '2026-12-14'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-12-14'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/adafruit_qtpy_esp32s3_n4r2.json
  verified: '2026-12-14'
- field: usb_serial
  url: https://www.adafruit.com/product/5700
  verified: '2026-12-14'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3
  verified: '2026-12-14'
- field: images.photo
  url: https://www.adafruit.com/product/5700
  verified: '2026-12-14'
- field: images.pinout
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3/pinouts
  verified: '2026-12-14'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3/factory-reset
  verified: '2026-12-14'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_qtpy_esp32s3_n4r2.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_qtpy_esp32s3_n4r2.json
  verified: '2026-12-18'
---

# Adafruit QT Py ESP32-S3 (4MB Flash / 2MB PSRAM)

Tiny ESP32-S3 board with native USB-C, STEMMA QT, RGB NeoPixel, and 4 MB flash / 2 MB PSRAM (product 5700).
