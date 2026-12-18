---
id: adafruit-funhouse
type: board
brand: adafruit
name: Adafruit FunHouse
aka:
- adafruit_funhouse_esp32s2
soc: esp32-s2
flash_mb: 4
psram_mb: 2
form_factor: funhouse
price_tier: medium
usb:
  connector: usb-c
  bridge: native
display: 1.54in 240x240 Color TFT
extras:
- dps310
- aht20
- light-sensor
- capacitive-touch
- buzzer
- rgb-led
- stemma-qt
notes:
- ESP32-S2 WiFi home-automation dev board with an onboard TFT and sensors.
- 'soc=esp32-s2 QUOTED: "ESP32-S2 240MHz Tensilica processor". flash_mb=4 QUOTED:
  "4 MByte of Flash". psram_mb=2 QUOTED: "2 MByte of PSRAM".'
- 'usb.connector=usb-c / bridge=native QUOTED: "USB C" and "native USB so it can act
  like a keyboard/mouse, MIDI device, disk drive". usb_serial omitted: esp32-s2 has
  USB-OTG only (no USB-Serial-JTAG peripheral).'
- 'display QUOTED: "1.54" Color TFT display with 240x240 pixels".'
- 'extras QUOTED: dps310 "DPS310 barometric pressure and temperature sensor"; aht20
  "AHT20 relative humidity and temperature sensor"; light-sensor "Front facing light
  sensor"; capacitive-touch "Three capacitive touch pads and one capacitive touch
  slider"; buzzer "Speaker/Buzzer can play tones and beeps"; rgb-led "Five mini RGB
  DotStar LEDs"; stemma-qt "STEMMA QT port".'
- A "Plug in socket for Mini PIR sensor (not included)" and "Three STEMMA 3 pin JST
  connectors" are provided but the PIR is not an onboard-fitted sensor, so it is not
  listed under extras.
- 'power omitted: no battery connector/charging stated (USB-powered). dimensions_mm
  omitted: not stated in mm. io omitted: no explicit broken-out GPIO count.'
getting_started: https://learn.adafruit.com/adafruit-funhouse
images:
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/102/128/medium800/sensors_Adafruit_FunHouse_ESP32-S2_pinout.png?1620920128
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
dimensions_mm:
- 85.0
- 56.0
- 10.8
platformio_definitions:
- id: adafruit_funhouse_esp32s2
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 1ff54095bc69acd58aa8061c0a04ddef57b1a3ab1f25731930f65b90c95042da
- id: adafruit_funhouse_esp32s2
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 5d86bc0a3fa5a79ccc08c44efc953dc9234c37643e66a24d2a106c945f41aa27
sources:
- field: '*'
  url: https://learn.adafruit.com/adafruit-funhouse
  verified: '2026-09-11'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-11'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-funhouse
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/102/128/medium800/sensors_Adafruit_FunHouse_ESP32-S2_pinout.png?1620920128
  verified: '2026-09-30'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-funhouse/factory-reset
  verified: '2026-12-06'
- field: dimensions_mm
  url: https://www.adafruit.com/product/4985
  verified: '2026-12-10'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_funhouse_esp32s2.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_funhouse_esp32s2.json
  verified: '2026-12-18'
---

# Adafruit FunHouse

ESP32-S2 home-automation dev board with a 1.54in 240x240 TFT, DPS310/AHT20 sensors, capacitive touch, DotStar LEDs, buzzer, and STEMMA QT.
