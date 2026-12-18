---
id: adafruit-feather-esp32-c6
type: board
brand: adafruit
name: Adafruit ESP32-C6 Feather
aka:
- ADAFRUIT_FEATHER_ESP32C6
soc: esp32-c6
flash_mb: 4
form_factor: feather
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
  power_out:
    rail_v:
    - 3.3
    rail_ma_max: 500
notes:
- '4 MB flash (vendor overview: "4MB of flash")'
- 'psram_mb OMITTED: the vendor page lists flash but does not state any PSRAM, so
  no value is recorded (absence is neutral, not asserted as zero)'
- LiPoly charging and monitoring with the MAX17048; STEMMA QT I2C port; status NeoPixel;
  second low-quiescent LDO (vendor cites as low as 17uA deep sleep)
- 'io.power_out QUOTED: vendor pinouts page states "These pins are the output from
  the 3.3V regulator, they can supply 500mA peak."'
- 'usb_serial derived from usb.bridge (native) + soc usb.type serial-jtag: the ESP32-C6
  flashes over its built-in USB Serial/JTAG core, not a UART bridge. Vendor overview:
  "It does have a ''built in'' USB Serial core that can be used for debugging, but
  it cannot act like a mouse, keyboard, or disk drive" and "cannot run UF2"'
- 'dimensions_mm OMITTED: no board dimensions stated on the vendor overview or pinouts
  pages'
- 'io.gpio_exposed/gpio_free OMITTED: vendor pinouts page does not print an explicit
  broken-out GPIO count, so no count is derived'
getting_started: https://learn.adafruit.com/adafruit-esp32-c6-feather
images:
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/139/939/medium800/adafruit_products_Adafruit_Feather_ESP32-C6_PrettyPins_2.png?1758739123
  photo: https://www.adafruit.com/images/480x360/5933-08.jpg
platformio_definitions:
- id: adafruit_feather_esp32c6
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: d6d5a023ab61c727fc00a4eda74399e2a93d8ca65b9176ed4bc9af6b50110c63
- id: adafruit_feather_esp32c6
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: e74770f8bdf039a0fb5af00dc17a3b29a99d506f1efe04ae0572bf54ec08bb1b
sources:
- field: '*'
  url: https://www.adafruit.com/product/5933
  verified: '2026-09-11'
- field: '*'
  url: https://learn.adafruit.com/adafruit-esp32-c6-feather/overview
  verified: '2026-09-11'
- field: io.power_out
  url: https://learn.adafruit.com/adafruit-esp32-c6-feather/pinouts
  verified: '2026-09-11'
- field: usb_serial
  url: https://learn.adafruit.com/adafruit-esp32-c6-feather/overview
  verified: '2026-09-11'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-11'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-esp32-c6-feather
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/139/939/medium800/adafruit_products_Adafruit_Feather_ESP32-C6_PrettyPins_2.png?1758739123
  verified: '2026-09-30'
- field: images
  url: https://www.adafruit.com/product/5933
  verified: '2026-12-14'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_feather_esp32c6.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_feather_esp32c6.json
  verified: '2026-12-18'
---

# Adafruit ESP32-C6 Feather

Feather-form ESP32-C6 board (Wi-Fi 6 / BLE 5 / 802.15.4): USB-C with native USB Serial/JTAG, LiPoly JST charging with MAX17048 monitor, NeoPixel, and STEMMA QT.
