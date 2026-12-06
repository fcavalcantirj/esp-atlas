---
id: adafruit-feather-esp32-s2-reverse-tft
type: board
brand: adafruit
name: Adafruit ESP32-S2 Reverse TFT Feather (4MB Flash 2MB PSRAM)
aka:
- ADAFRUIT_FEATHER_ESP32S2_REVTFT
soc: esp32-s2
flash_mb: 4
psram_mb: 2
form_factor: feather
price_tier: medium
usb:
  connector: usb-c
  bridge: native
power:
  battery_connector: true
  charging: true
display: 1.14in 240x135 IPS ST7789
extras:
- rgb-led
- stemma-qt
io:
  power_out:
    rail_v:
    - 3.3
    rail_ma_max: 500
notes:
- 4 MB flash, 2 MB PSRAM
- Color 1.14" IPS TFT, 240x135 pixels, ST7789 chipset, mounted on the reverse (button)
  side of the board
- LiPoly battery with built-in USB-C charging; LC709203 I2C battery monitor
- Three user tactile buttons (D0 -- also BOOT, D1, D2); NeoPixel with pin-controlled
  power; STEMMA QT connector with switchable power; On/Charge/User LEDs
- 'io.power_out QUOTED: vendor pinouts page states "These pins are the output from
  the 3.3V regulator, they can supply 500mA peak."'
- 'usb_serial OMITTED: soc esp32-s2 usb.type is otg-full-speed with no serial-JTAG
  peripheral, so there is no native-usb-serial-jtag path (matches sibling adafruit-feather-esp32-s2)'
- 'dimensions_mm OMITTED: no board dimensions stated on the vendor overview or pinouts
  pages'
- 'io.gpio_exposed/gpio_free OMITTED: vendor pinouts page does not print an explicit
  broken-out GPIO count, so no count is derived'
getting_started: https://learn.adafruit.com/esp32-s2-reverse-tft-feather
images:
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/139/947/medium800/adafruit_products_Adafruit_Reverse_TFT_Feather_ESP32-S2_Pinout.png?1758743307
platformio_definitions:
- id: adafruit_feather_esp32s2_reversetft
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 03775908184665adbdf820f6aaaabf21f4734a14d473c45b5b613e768cb816eb
- id: adafruit_feather_esp32s2_reversetft
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: a39fc57abf2387f13719726bd867f0d95bb512b57c6782cc23670774a71094cd
download_mode:
  mode: manual
  steps: 'Entering the ROM bootloader is easy. Complete the following steps. Before
    you start, make sure your ESP32-S2/S3 is plugged into USB port to your computer
    using a data/sync cable. Charge-only cables will not work! To enter the bootloader:
    Press and hold the BOOT/DFU button down. Don''t let go of it yet! Press and release
    the Reset button. You should still have the BOOT/DFU button pressed while you
    do this. Now you can release the BOOT/DFU button'
dimensions_mm:
- 52.0
- 23.0
- 9.7
sources:
- field: '*'
  url: https://www.adafruit.com/product/5345
  verified: '2026-09-11'
- field: '*'
  url: https://learn.adafruit.com/esp32-s2-reverse-tft-feather/overview
  verified: '2026-09-11'
- field: io.power_out
  url: https://learn.adafruit.com/esp32-s2-reverse-tft-feather/pinouts
  verified: '2026-09-11'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-11'
- field: getting_started
  url: https://learn.adafruit.com/esp32-s2-reverse-tft-feather
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/139/947/medium800/adafruit_products_Adafruit_Reverse_TFT_Feather_ESP32-S2_Pinout.png?1758743307
  verified: '2026-09-30'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_feather_esp32s2_reversetft.json
  verified: '2026-11-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_feather_esp32s2_reversetft.json
  verified: '2026-11-22'
- field: download_mode
  url: https://learn.adafruit.com/esp32-s2-reverse-tft-feather/factory-reset
  verified: '2026-12-06'
- field: dimensions_mm
  url: https://www.adafruit.com/product/5345
  verified: '2026-12-06'
---

# Adafruit ESP32-S2 Reverse TFT Feather

Feather-form ESP32-S2 board with a reverse-mounted 1.14in 240x135 IPS display and three user buttons, native USB-C, LiPoly charging, NeoPixel, and STEMMA QT.
