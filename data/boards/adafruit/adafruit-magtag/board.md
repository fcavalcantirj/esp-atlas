---
id: adafruit-magtag
type: board
brand: adafruit
name: Adafruit MagTag 2.9" Grayscale E-Ink WiFi Display
aka:
- adafruit_magtag29_esp32s2
soc: esp32-s2
flash_mb: 4
psram_mb: 2
form_factor: magtag
price_tier: medium
usb:
  connector: usb-c
  bridge: native
power:
  battery_connector: true
  charging: true
display: 2.9in 296x128 grayscale E-Ink
extras:
- rgb-led
- accelerometer
- speaker
- light-sensor
- stemma-qt
notes:
- ESP32-S2 board with a 2.9" grayscale E-Ink display.
- 'soc=esp32-s2 QUOTED: "ESP32-S2 240MHz Tensilica processor". flash_mb=4 QUOTED:
  "4 MByte of Flash". psram_mb=2 QUOTED: "2 MByte of PSRAM".'
- 'usb.connector=usb-c / bridge=native QUOTED: "USB C power and data connector" and
  "native USB so it can act like a keyboard/mouse, MIDI device, disk drive, etc".
  usb_serial omitted: esp32-s2 has USB-OTG only (no USB-Serial-JTAG peripheral).'
- 'power QUOTED: "a spot for a 350 or 420 mAh battery and built in battery charging
  over USB C".'
- 'display QUOTED: "2.9" grayscale display with 296x128 pixels. Each pixel can be
  white, light gray, dark gray or black".'
- 'extras QUOTED: rgb-led "Four RGB side-emitting NeoPixels"; accelerometer "Triple-axis
  accelerometer (LIS3DH)"; speaker "Speaker/Buzzer with mini class D amplifier"; light-sensor
  "Front facing light sensor"; stemma-qt "STEMMA QT port". ("Four buttons" also present
  but not listed as a peripheral extra.)'
- 'dimensions_mm omitted: not stated in mm. io omitted: no explicit broken-out GPIO
  count.'
getting_started: https://learn.adafruit.com/adafruit-magtag
images:
  pinout: https://cdn-learn.adafruit.com/assets/assets/000/102/127/medium800/adafruit_products_Adafruit_MagTag_ESP32-S2_pinout.png?1620920094
  photo: https://www.adafruit.com/images/480x360/4800-10.jpg
download_mode:
  mode: manual
  steps: 'Entering the ROM bootloader is easy. Complete the following steps. Before
    you start, make sure your ESP32-S2/S3 is plugged into USB port to your computer
    using a data/sync cable. Charge-only cables will not work! Turn on the On/Off
    switch - check that you see the power light on so you know the board is powered,
    a prerequisite! To enter the bootloader: Press and hold the BOOT/DFU button down.
    Don''t let go of it yet! Press and release the Reset button. You should still
    have the BOOT/DFU button pressed while you do this. Now you can release the BOOT/DFU
    button'
dimensions_mm:
- 80.0
- 53.5
- 12.0
platformio_definitions:
- id: adafruit_magtag29_esp32s2
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: bc6c189238c8786a39feb679c87fa5e0d04c2403a35cd246f8802abcd73cb207
- id: adafruit_magtag29_esp32s2
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: ebaec28970d9803ae0239c8f29dc9affe8e2e28a10b6dcfc30f4c9806e79b380
sources:
- field: '*'
  url: https://learn.adafruit.com/adafruit-magtag
  verified: '2026-09-11'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-11'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-magtag
  verified: '2026-09-11'
- field: images.pinout
  url: https://cdn-learn.adafruit.com/assets/assets/000/102/127/medium800/adafruit_products_Adafruit_MagTag_ESP32-S2_pinout.png?1620920094
  verified: '2026-09-30'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-magtag/factory-reset
  verified: '2026-12-06'
- field: dimensions_mm
  url: https://www.adafruit.com/product/4800
  verified: '2026-12-10'
- field: images
  url: https://www.adafruit.com/product/4800
  verified: '2026-12-10'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/adafruit_magtag29_esp32s2.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/adafruit_magtag29_esp32s2.json
  verified: '2026-12-18'
---

# Adafruit MagTag

ESP32-S2 board with a 2.9in 296x128 grayscale E-Ink display, four NeoPixels, LIS3DH accelerometer, speaker, light sensor, LiPoly charging, and STEMMA QT.
