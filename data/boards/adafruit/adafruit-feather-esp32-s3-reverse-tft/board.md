---
id: adafruit-feather-esp32-s3-reverse-tft
type: board
brand: adafruit
name: Adafruit ESP32-S3 Reverse TFT Feather (4MB Flash 2MB PSRAM)
aka:
- ADAFRUIT_FEATHER_ESP32S3_REVTFT
soc: esp32-s3
flash_mb: 4
psram_mb: 2
form_factor: feather
price_tier: medium
usb:
  connector: usb-c
  bridge: native
usb_serial: native-usb-serial-jtag
power:
  battery_connector: true
  charging: true
display: 1.14in 240x135 IPS ST7789
extras:
- rgb-led
- stemma-qt
io:
  gpio_exposed: 23
  gpio_free: 18
  power_out:
    rail_v:
    - 3.3
    rail_ma_max: 500
notes:
- 4 MB flash, 2 MB PSRAM, 512 KB SRAM
- Display mounted on the reverse side of the board
- LiPoly battery with built-in USB-C charging; MAX17048 I2C battery monitor
- Three user tactile buttons (D0, D1, D2); STEMMA QT connector with switchable power
- Dimensions not specified on the product page (omitted)
- 'io.power_out QUOTED: vendor page states "3.3V - These pins are the output from
  the 3.3V regulator, they can supply 500mA peak."'
- 'io.gpio_exposed=23 QUOTED: vendor pinouts page lists broken-out header pads D5,
  D6, D9, D10, D11, D12, D13 (7 digital), A0-A5 (6 analog, dual-named D8/D14-D18),
  SCK/MOSI/MISO (SPI), RX/TX (UART), SCL/SDA (I2C) = 20, plus the three user button
  pins D0/D1/D2 which the vendor page confirms are also header-broken-out = 23 GPIO-capable
  pads. io.gpio_free=18 DERIVED: cross-referencing the vendor firmware repo''s own
  CircuitPython board pin-definition (pins.c) maps every header pad to a GPIO -- of
  esp32-s3''s soc.reserved_pins, GPIO0 (D0/BOOT, strapping), GPIO3 (SDA, strapping),
  and GPIO35/36/37 (MOSI/SCK/MISO, usb_flash_tied) are exposed pads (5 total); the
  onboard TFT is wired to dedicated non-header pins GPIO40/41/42/45 (TFT_DC/RESET/CS/BACKLIGHT)
  and NeoPixel to GPIO7/21/33, none of which count against the header -- so 23 - 5
  = 18'
- usb_serial derived from usb.bridge (native) + soc usb.type otg-full-speed + serial-jtag
getting_started: https://learn.adafruit.com/esp32-s3-reverse-tft-feather
images:
  photo: https://cdn-learn.adafruit.com/guides/images/000/003/759/medium800/5691-01.jpg
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/139/943/medium800/adafruit_products_Adafruit_ESP32-S3_Reverse_TFT_Feather_Pinout.png?1758743002
platformio_definitions:
- id: adafruit_feather_esp32s3_reversetft
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 66b9ce211b54d41c464ca7daa35064fc1893978055926ed78e1bd8c2bc387886
- id: adafruit_feather_esp32s3_reversetft
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 9a120c64b9a0157085fb5362f9abef7e967388f6017dc084a65b6e7aa932b774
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
  url: https://www.adafruit.com/product/5691
  verified: '2026-08-22'
- field: io.power_out
  url: https://learn.adafruit.com/esp32-s3-reverse-tft-feather/pinouts
  verified: '2026-08-26'
- field: io.gpio_exposed
  url: https://learn.adafruit.com/esp32-s3-reverse-tft-feather/pinouts
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://github.com/adafruit/circuitpython/blob/main/ports/espressif/boards/adafruit_feather_esp32s3_reverse_tft/pins.c
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/adafruit_feather_esp32s3_reversetft.json
  verified: '2026-09-07'
- field: usb_serial
  url: https://www.adafruit.com/product/5691
  verified: '2026-09-07'
- field: getting_started
  url: https://learn.adafruit.com/esp32-s3-reverse-tft-feather
  verified: '2026-09-11'
- field: images
  url: https://learn.adafruit.com/esp32-s3-reverse-tft-feather
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/139/943/medium800/adafruit_products_Adafruit_ESP32-S3_Reverse_TFT_Feather_Pinout.png?1758743002
  verified: '2026-09-30'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_feather_esp32s3_reversetft.json
  verified: '2026-11-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_feather_esp32s3_reversetft.json
  verified: '2026-11-22'
- field: download_mode
  url: https://learn.adafruit.com/esp32-s3-reverse-tft-feather/factory-reset
  verified: '2026-12-06'
---

# Adafruit ESP32-S3 Reverse TFT Feather

Feather-form ESP32-S3 board with a reverse-mounted 1.14in 240x135 IPS display, native USB-C, LiPoly charging, and STEMMA QT.
