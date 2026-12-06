---
id: adafruit-qt-py-esp32-s2
type: board
brand: adafruit
name: Adafruit QT Py ESP32-S2 WiFi Dev Board with STEMMA QT
soc: esp32-s2
flash_mb: 4
psram_mb: 2
form_factor: qt-py
price_tier: cheap
dimensions_mm:
- 21.8
- 17.9
usb:
  connector: usb-c
  bridge: native
power:
  battery_connector: true
  charging: false
extras:
- rgb-led
- stemma-qt
io:
  gpio_exposed: 11
  gpio_free: 11
  power_out:
    rail_v:
    - 3.3
    rail_ma_max: 600
notes:
- 4 MB flash, 2 MB PSRAM
- Battery input pads on underside with diode protection for external packs up to 6V;
  no onboard charging circuit
- Same size, form factor, and pinout as Seeed Studio XIAO
- 'io.gpio_exposed=11 QUOTED: vendor page states "There are eleven GPIO pins broken
  out to pads."'
- 'io.power_out QUOTED: vendor page states "These pins are the output from the 3.3V
  regulator, they can supply 600mA peak."'
- 'io.gpio_free=11 DERIVED: cross-referencing the vendor firmware repo''s own CircuitPython
  board pin-definition (pins.c) maps the eleven pads to GPIO5-9, 16-18, 35-37 -- none
  of esp32-s2''s soc.reserved_pins (strapping 0/45/46, input_only 46, usb_flash_tied
  19/20) are among them; the BOOT button (GPIO0) and the STEMMA QT connector''s dedicated
  I2C (SCL1/SDA1, GPIO40/41) and NeoPixel (GPIO38/39) sit off the eleven counted pads
  -- so 11 - 0 = 11'
getting_started: https://learn.adafruit.com/adafruit-qt-py-esp32-s2
images:
  photo: https://cdn-learn.adafruit.com/guides/images/000/003/494/medium800/QTESP_top_angle.jpg
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/107/478/medium800/adafruit_products_QTESP_pinouts_guide.jpg?1640105584
usb_serial: other
platformio_definitions:
- id: adafruit_qtpy_esp32s2
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 95a53ce38c73412d4d87f5517d0d4a134056b7b636f70b446c0b2932fa251c88
- id: adafruit_qtpy_esp32s2
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: cc7677e99e52574a43e4f99e71305574e9dda4b475177364b802176debc0c3ed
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
  url: https://www.adafruit.com/product/5325
  verified: '2026-08-22'
- field: io.gpio_exposed
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s2/pinouts
  verified: '2026-08-26'
- field: io.power_out
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s2/pinouts
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://github.com/adafruit/circuitpython/blob/main/ports/espressif/boards/adafruit_qtpy_esp32s2/pins.c
  verified: '2026-08-26'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s2
  verified: '2026-09-13'
- field: images
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s2
  verified: '2026-09-13'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/107/478/medium800/adafruit_products_QTESP_pinouts_guide.jpg?1640105584
  verified: '2026-09-30'
- field: usb_serial
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s2
  verified: '2026-10-03'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_qtpy_esp32s2.json
  verified: '2026-11-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_qtpy_esp32s2.json
  verified: '2026-11-22'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-s2/factory-reset
  verified: '2026-12-06'
---

# Adafruit QT Py ESP32-S2

Tiny ESP32-S2 board with native USB-C, STEMMA QT, RGB NeoPixel, and 4 MB flash / 2 MB PSRAM.
