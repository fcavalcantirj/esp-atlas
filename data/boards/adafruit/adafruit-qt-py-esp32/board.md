---
id: adafruit-qt-py-esp32
type: board
brand: adafruit
name: Adafruit QT Py ESP32 Pico
aka:
- adafruit_qtpy_esp32_pico
soc: esp32
flash_mb: 8
psram_mb: 2
form_factor: qt-py
price_tier: cheap
usb:
  connector: usb-c
  bridge: cp2102n-or-ch9102f
usb_serial: usb-uart-bridge-unspecified
power:
  battery_connector: true
  charging: false
extras:
- rgb-led
- stemma-qt
io:
  gpio_exposed: 11
notes:
- 8 MB flash, 2 MB PSRAM on the ESP32 PICO-D4 module
- 'flash_mb=8 QUOTED: guide states "8 MB of Flash memory". psram_mb=2 QUOTED: guide
  states "2 MB of PSRAM".'
- 'Battery input pads on underside with diode protection for external packs up to
  6V; no onboard charging. QUOTED: "Battery input pads on underside with diode protection
  for external battery packs up to 6V input".'
- 'usb.bridge/usb_serial: this plain-ESP32 board has no native USB, so it flashes
  over a USB-serial bridge; the pinouts page documents two production variants --
  QUOTED "The CH9102F USB to serial converter can handle 50bps to 4Mbps max rate."
  and "The CP2102N USB to serial converter can handle 3 mbps max rate." Because the
  fitted chip varies by run, usb_serial is recorded as usb-uart-bridge-unspecified.'
- 'io.gpio_exposed=11 QUOTED: pinouts page states "There are eleven GPIO pins broken
  out to pads." (gpio_free omitted -- no vendor-printed free count and not derived
  here).'
- 'extras QUOTED: "Built-in RGB NeoPixel LED with power control" and "STEMMA QT plug-n-play
  connector".'
getting_started: https://learn.adafruit.com/adafruit-qt-py-esp32-pico
images:
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/112/309/medium800/adafruit_products_Adafruit_QT_Py_ESP32-Pico_Pinout.png?1654628457
  photo: https://www.adafruit.com/images/480x360/5395-00.jpg
dimensions_mm:
- 22.0
- 17.9
- 5.9
platformio_definitions:
- id: adafruit_qtpy_esp32
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: bafdbe6208f0ac85e927722cface59f2cb85f4576598492edf0c9e820698b910
- id: adafruit_qtpy_esp32
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: e9e11c69c95d39a90ca0a07df09f11b5a9cbcad1f0dfa2d6d949c3a0d76d57e2
sources:
- field: '*'
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-pico
  verified: '2026-09-11'
- field: usb_serial
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-pico/pinouts
  verified: '2026-09-11'
- field: io.gpio_exposed
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-pico/pinouts
  verified: '2026-09-11'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-11'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-qt-py-esp32-pico
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/112/309/medium800/adafruit_products_Adafruit_QT_Py_ESP32-Pico_Pinout.png?1654628457
  verified: '2026-09-30'
- field: dimensions_mm
  url: https://www.adafruit.com/product/5395
  verified: '2026-12-14'
- field: images
  url: https://www.adafruit.com/product/5395
  verified: '2026-12-14'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_qtpy_esp32.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_qtpy_esp32.json
  verified: '2026-12-18'
---

# Adafruit QT Py ESP32 Pico

QT Py-form ESP32 PICO-D4 board with USB-C, STEMMA QT, RGB NeoPixel, and 8 MB flash / 2 MB PSRAM.
