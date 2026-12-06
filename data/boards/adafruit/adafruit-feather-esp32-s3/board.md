---
id: adafruit-feather-esp32-s3
type: board
brand: adafruit
name: Adafruit ESP32-S3 Feather (4MB Flash 2MB PSRAM)
soc: esp32-s3
flash_mb: 4
psram_mb: 2
form_factor: feather
price_tier: medium
dimensions_mm:
- 52.3
- 22.7
usb:
  connector: usb-c
  bridge: native
usb_serial: native-usb-serial-jtag
power:
  battery_connector: true
  charging: true
extras:
- rgb-led
- stemma-qt
io:
  gpio_exposed: 20
  gpio_free: 16
  power_out:
    rail_v:
    - 3.3
    rail_ma_max: 500
notes:
- 'Main variant: 4 MB flash, 2 MB PSRAM; alternate: 8 MB flash, no PSRAM'
- MAX17048 battery monitor, JST LiPoly, NeoPixel, STEMMA QT
- 'io.power_out QUOTED: vendor page states "These pins are the output from the 3.3V
  regulator, they can supply 500mA peak."'
- 'io.gpio_exposed=20 QUOTED: vendor pinouts page lists broken-out header pads D5,
  D6, D9, D10, D11, D12, D13 (7 digital), A0-A5 (6 analog, dual-named D8/D14-D18),
  SCK/MOSI/MISO (SPI), RX/TX (UART), SCL/SDA (I2C) = 20 GPIO-capable pads (RST/EN
  are control pins, not counted); same Feather pin-naming as adafruit-feather-esp32-s2.
  io.gpio_free=16 DERIVED: cross-referencing the vendor firmware repo''s own CircuitPython
  board pin-definition (pins.c) maps every header pad to GPIO3-4, 5-6, 8-18, or 35-39
  -- of esp32-s3''s soc.reserved_pins, GPIO3 (SDA, strapping) and GPIO35/36/37 (MOSI/SCK/MISO,
  usb_flash_tied) are exposed pads; NeoPixel/ I2C_POWER/NEOPIXEL_POWER sit on GPIO7/21/33,
  off-header -- so 20 - 4 = 16'
- usb_serial derived from usb.bridge (native) + soc usb.type otg-full-speed + serial-jtag
getting_started: https://learn.adafruit.com/adafruit-esp32-s3-feather
images:
  photo: https://cdn-learn.adafruit.com/guides/images/000/003/568/medium800/FESPS3_top_angle.jpg
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/139/614/medium800/adafruit_products_Artboard_1_4x.png?1757533230
platformio_definitions:
- id: adafruit_feather_esp32s3
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 942805fc9d9d9c6be909d7baa0448098b4c29531868c4d9f11162b5557edcb06
- id: adafruit_feather_esp32s3
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 3b641508d6f5574aa8c08a6d6850c12447b156723cf6651c2bbc6bd5d8d3e97a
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
  url: https://www.adafruit.com/product/5477
  verified: '2026-08-21'
- field: '*'
  url: https://learn.adafruit.com/adafruit-esp32-s3-feather/overview
  verified: '2026-08-21'
- field: io.power_out
  url: https://learn.adafruit.com/adafruit-esp32-s3-feather/pinouts
  verified: '2026-08-26'
- field: io.gpio_exposed
  url: https://learn.adafruit.com/adafruit-esp32-s3-feather/pinouts
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://github.com/adafruit/circuitpython/blob/main/ports/espressif/boards/adafruit_feather_esp32s3_4mbflash_2mbpsram/pins.c
  verified: '2026-08-26'
- field: usb_serial
  url: https://www.adafruit.com/product/5477
  verified: '2026-09-07'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-esp32-s3-feather
  verified: '2026-09-11'
- field: images
  url: https://learn.adafruit.com/adafruit-esp32-s3-feather
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/139/614/medium800/adafruit_products_Artboard_1_4x.png?1757533230
  verified: '2026-09-30'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_feather_esp32s3.json
  verified: '2026-11-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_feather_esp32s3.json
  verified: '2026-11-22'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-esp32-s3-feather/factory-reset
  verified: '2026-12-06'
---

# Adafruit ESP32-S3 Feather (4MB Flash 2MB PSRAM)

Feather-form ESP32-S3 board: native USB-C, LiPo JST + charging, NeoPixel, STEMMA QT.
