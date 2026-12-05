---
id: adafruit-metro-esp32-s3
type: board
brand: adafruit
name: Adafruit Metro ESP32-S3 (16MB Flash 8MB PSRAM)
aka:
- METRO_ESP32S3
soc: esp32-s3
flash_mb: 16
psram_mb: 8
form_factor: metro
price_tier: medium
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
  gpio_exposed: 25
  gpio_free: 24
  power_out:
    rail_v:
    - 3.3
    rail_ma_max: 400
notes:
- 16 MB flash, 8 MB Octal PSRAM, 512 KB SRAM
- LiPoly battery connector with built-in charging; MAX17048 I2C battery monitor
- STEMMA QT connector with switchable power; JTAG 2x5 debug header; Revision B (Nov
  2023) fixed NeoPixel/SPI/SD-card pin conflicts with PSRAM
- Dimensions not specified on the product page (omitted)
- 'io.power_out QUOTED: vendor page states "This is the output pin from the 3.3V regulator,
  you can grab up to 400mA from this regulator for accessories, it''s also used by
  the ESP32-S3 which can have spiky current draw."'
- 'io.gpio_exposed=25 QUOTED: vendor pinouts page lists RX/TX (D0/D1), D2-D13 (12
  digital pins), A0-A5 (6 analog), SCL/SDA (I2C), and SCK/MOSI/MISO (ICSP header)
  = 25 GPIO-capable pads. io.gpio_free=24 DERIVED: cross-referencing the vendor firmware
  repo''s own CircuitPython board pin-definition (pins.c) maps every header pad to
  a GPIO -- of esp32-s3''s soc.reserved_pins, only GPIO3 (D3, strapping) is exposed;
  the onboard MicroSD slot shares the same ICSP SCK/MOSI/ MISO bus (not exclusive)
  but its SD_CS (GPIO45, itself strapping) is a dedicated internal signal with no
  header pad, and NeoPixel (GPIO46) is likewise off-header -- so 25 - 1 = 24'
- usb_serial derived from usb.bridge (native) + soc usb.type otg-full-speed + serial-jtag
getting_started: https://learn.adafruit.com/adafruit-metro-esp32-s3
images:
  photo: https://cdn-learn.adafruit.com/guides/images/000/003/865/medium800/MS3F_top_angle.jpg
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/123/894/medium800/adafruit_products_MS3_pinouts.jpg?1692825286
platformio_definitions:
- id: adafruit_metro_esp32s3
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 600de50860b6ab0edcd1d527faf81531cebfd9b0bc59a292c4987c28cc649f09
- id: adafruit_metro_esp32s3
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 87705b2eab7ed70ef304a7cace2ecc786322a4b82f46f715576ed601a4f887d5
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
  url: https://www.adafruit.com/product/5500
  verified: '2026-08-22'
- field: io.power_out
  url: https://learn.adafruit.com/adafruit-metro-esp32-s3/pinouts
  verified: '2026-08-26'
- field: io.gpio_exposed
  url: https://learn.adafruit.com/adafruit-metro-esp32-s3/pinouts
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://github.com/adafruit/circuitpython/blob/main/ports/espressif/boards/adafruit_metro_esp32s3/pins.c
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/adafruit_metro_esp32s3.json
  verified: '2026-09-07'
- field: usb_serial
  url: https://www.adafruit.com/product/5500
  verified: '2026-09-07'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-metro-esp32-s3
  verified: '2026-09-12'
- field: images
  url: https://learn.adafruit.com/adafruit-metro-esp32-s3
  verified: '2026-09-12'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/123/894/medium800/adafruit_products_MS3_pinouts.jpg?1692825286
  verified: '2026-09-30'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_metro_esp32s3.json
  verified: '2026-11-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_metro_esp32s3.json
  verified: '2026-11-22'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-metro-esp32-s3/factory-reset
  verified: '2026-12-04'
---

# Adafruit Metro ESP32-S3

Arduino Uno-form-factor ESP32-S3 board with native USB-C, 16 MB flash / 8 MB PSRAM, LiPoly charging, and STEMMA QT.
