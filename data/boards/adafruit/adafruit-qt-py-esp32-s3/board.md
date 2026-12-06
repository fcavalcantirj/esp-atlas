---
id: adafruit-qt-py-esp32-s3
type: board
brand: adafruit
name: Adafruit QT Py ESP32-S3 WiFi Dev Board with STEMMA QT (8MB Flash No PSRAM)
aka:
- adafruit_qtpy_esp32s3_nopsram
soc: esp32-s3
flash_mb: 8
psram_mb: 0
form_factor: qt-py
price_tier: cheap
dimensions_mm:
- 21.7
- 17.8
usb:
  connector: usb-c
  bridge: native
usb_serial: native-usb-serial-jtag
power:
  battery_connector: true
  charging: false
extras:
- rgb-led
- stemma-qt
io:
  gpio_exposed: 11
  gpio_free: 8
  power_out:
    rail_v:
    - 3.3
    rail_ma_max: 600
notes:
- 8 MB flash, no PSRAM (this product, 5426); a separate 4 MB flash / 2 MB PSRAM variant
  is sold as product 5700
- Battery input pads on underside with diode protection for external packs up to 6V;
  no onboard charging circuit
- 'io.gpio_exposed=11 QUOTED: vendor page states "There are eleven GPIO pins broken
  out to pads."'
- 'io.power_out QUOTED: vendor page states "These pins are the output from the 3.3V
  regulator, they can supply 600mA peak."'
- 'io.gpio_free=8 DERIVED: cross-referencing the vendor firmware repo''s own CircuitPython
  board pin-definition (pins.c) maps the eleven pads to GPIO5-9, 16-18, 35-37 -- of
  esp32-s3''s soc.reserved_pins, GPIO35/36/37 (MOSI/SCK/MISO, usb_flash_tied) are
  among them; the BOOT button (GPIO0) and the STEMMA QT connector''s dedicated I2C
  (SCL1/SDA1, GPIO40/41) and NeoPixel (GPIO38/39) sit off the eleven counted pads
  -- so 11 - 3 = 8'
- usb_serial derived from usb.bridge (native) + soc usb.type otg-full-speed + serial-jtag
getting_started: https://learn.adafruit.com/adafruit-qt-py-esp32-s3
images:
  photo: https://cdn-learn.adafruit.com/guides/images/000/003/608/medium800/5426-00.jpg
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/117/412/medium800/adafruit_products_Adafruit_QT_Py_ESP32-S3_Pinout_updated.png?1673269364
download_mode:
  mode: manual
  steps: 'Entering the ROM bootloader is easy. Complete the following steps. Before
    you start, make sure your ESP32-S2/S3 is plugged into USB port to your computer
    using a data/sync cable. Charge-only cables will not work! To enter the bootloader:
    Press and hold the BOOT/DFU button down. Don''t let go of it yet! Press and release
    the Reset button. You should still have the BOOT/DFU button pressed while you
    do this. Now you can release the BOOT/DFU button'
sources:
- field: '*'
  url: https://www.adafruit.com/product/5426
  verified: '2026-08-22'
- field: io.gpio_exposed
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3/pinouts
  verified: '2026-08-26'
- field: io.power_out
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3/pinouts
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://github.com/adafruit/circuitpython/blob/main/ports/espressif/boards/adafruit_qtpy_esp32s3_nopsram/pins.c
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/adafruit_qtpy_esp32s3_nopsram.json
  verified: '2026-09-07'
- field: usb_serial
  url: https://www.adafruit.com/product/5426
  verified: '2026-09-07'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3
  verified: '2026-09-11'
- field: images
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/117/412/medium800/adafruit_products_Adafruit_QT_Py_ESP32-S3_Pinout_updated.png?1673269364
  verified: '2026-09-30'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s3/factory-reset
  verified: '2026-12-06'
---

# Adafruit QT Py ESP32-S3

Tiny ESP32-S3 board with native USB-C, STEMMA QT, RGB NeoPixel, and 8 MB flash / no PSRAM.
