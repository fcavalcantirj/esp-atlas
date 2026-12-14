---
id: adafruit-pycamera-s3
type: board
brand: adafruit
name: Adafruit pyCamera S3 (MEMENTO)
aka:
- adafruit_camera_esp32s3
soc: esp32-s3
flash_mb: 4
psram_mb: 2
form_factor: memento
price_tier: medium
usb:
  connector: usb-c
power:
  battery_connector: true
  charging: true
display: 1.54in 240x240 Color TFT
extras:
- camera
- mic
- accelerometer
- stemma-qt
- sd-card
notes:
- ESP32-S3 camera board retailed as the Adafruit MEMENTO.
- 'soc/flash/psram QUOTED: "ESP32-S3 module with 4 MB Flash, 2 MB PSRAM".'
- 'usb.connector=usb-c QUOTED: "USB Type C". usb.bridge/usb_serial omitted: the guide
  does not explicitly state native-USB flashing wording, so left uncited rather than
  assumed.'
- 'power QUOTED: "LiPoly battery charging support" and "Use a 3.7/4.2V 350mA or 420mA
  battery".'
- 'display QUOTED: "1.54" 240x240 Color TFT".'
- 'extras QUOTED: camera "OV5640 camera module with 72 degree view and auto-focus
  motor"; mic "Analog Microphone"; accelerometer "LIS3DH Accelerometer"; stemma-qt
  "I2C Stemma QT Port"; sd-card "MicroSD card slot".'
- 'dimensions_mm omitted: not stated in mm on the guide. io omitted: no explicit broken-out
  GPIO count.'
getting_started: https://learn.adafruit.com/adafruit-memento-camera-board
download_mode:
  mode: manual
  steps: 'Entering the ROM bootloader is easy. Complete the following steps. Before
    you start, make sure your ESP32-S2/S3 is plugged into USB port to your computer
    using a data/sync cable. Charge-only cables will not work! Turn on the On/Off
    switch - check that you see the green power light on so you know the board is
    powered, a prerequisite! To enter the bootloader: Press and hold the BOOT/DFU
    button down. Don''t let go of it yet! Press and release the Reset button. You
    should still have the BOOT/DFU button pressed while you do this. Now you can release
    the BOOT/DFU button'
dimensions_mm:
- 63.6
- 63.3
- 13.0
sources:
- field: '*'
  url: https://learn.adafruit.com/adafruit-memento-camera-board
  verified: '2026-09-11'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-11'
- field: getting_started
  url: https://learn.adafruit.com/adafruit-memento-camera-board
  verified: '2026-09-11'
- field: download_mode
  url: https://learn.adafruit.com/adafruit-memento-camera-board/factory-reset
  verified: '2026-12-06'
- field: dimensions_mm
  url: https://www.adafruit.com/product/5420
  verified: '2026-12-14'
---

# Adafruit pyCamera S3 (MEMENTO)

ESP32-S3 DIY camera board with an OV5640 sensor, 1.54in color TFT, analog mic, LIS3DH accelerometer, microSD, and STEMMA QT.
