---
id: analoglamb-maple-eye-esp32-s3
type: board
brand: analoglamb
name: Maple Eye ESP32-S3
aka:
- Maple Eye ESP32-S3 Alef
- ESP32S3 CAM LCD
- esp32s3camlcd
module: esp32-s3-wroom-1
flash_mb: 8
psram_mb: 8
usb:
  connector: micro-usb
  bridge: native
power:
  battery_connector: true
  charging: true
display: 2x 3.3 cm TFT LCD (front and back, one selected by a switch)
extras:
- camera
- mic
- imu
- sd-card
notes:
- Espressif's article describes it as "a small-sized AI development board based on
  Espressif's ESP32-S3 and ESP-WHO" made by AnalogLamb, and lists it as "Compatible
  with Espressif ESP32-S3-EYE"; it is a distinct AnalogLamb board, not Espressif's
  own ESP32-S3-EYE
- 'Memory per the article: "an 8 MB Octal PSRAM and an 8 MB flash"; the module is
  an ESP32-S3-WROOM-1 per AnalogLamb''s schematic and BOM (U1), whose part variant
  they do not name'
- 'Displays per the article: "Two 3.3 cm TFT LCD displays on the front and back. Select
  which one to use with a switch"; the schematic wires both 12-pin SPI LCD headers
  (J5, J6) to the same bus and selects one with the two-way DIP switch SW1. Resolution
  and driver IC are not stated by any cited page (omitted)'
- 'Camera per the article: "OV2640 camera with 2 Megapixels"; the schematic connects
  it through a 24-pin 0.5 mm FPC connector (J4, FH34SRJ-24S-0.5SH) on a DVP bus'
- 'USB: the article names "debugging through a micro-USB port"; the schematic routes
  the micro-USB connector (J1) D+/D- through 0 ohm resistors straight to the module''s
  IO20/IO19, with no USB-UART bridge on the board'
- 'Onboard parts per AnalogLamb''s BOM: an MSM261S4030H0R I2S MEMS microphone (U6),
  a QMA7981 3-axis accelerometer (U7), a ME4054B-N single-cell Li battery charger
  (U2) with a 2-pin PH battery connector (J2), a CW2015 fuel gauge (U3), a Molex microSD
  connector (J7) and BOOT, EN, MENU, PLAY, UP and DOWN push buttons; the four user
  buttons share one ADC input (IO1) per the schematic'
- The pioarduino board definition esp32s3camlcd ("ESP32S3 CAM LCD") names Espressif
  as its vendor but links to Espressif's article about this AnalogLamb board
- Board dimensions are not stated by any cited page (omitted)
platformio_definitions:
- id: esp32s3camlcd
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: baf74e520ce942edc8d0eea31e417ae21e917b99e1e79818d079aed7a73f527c
- id: esp32s3camlcd
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 3775c90b27af14e52281b478c87a55140399e12981bd9f8cddb25c65beca413c
sources:
- field: '*'
  url: https://www.espressif.com/en/news/Maple_Eye_ESP32-S3
  verified: '2026-12-21'
- field: '*'
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/Schematic/SCH__Maple_Eye_ESP32S3_Alef.pdf
  verified: '2026-12-21'
- field: '*'
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/BOM/Maple_Eye_ESP32S3_Alef.csv
  verified: '2026-12-21'
- field: name
  url: https://www.espressif.com/en/news/Maple_Eye_ESP32-S3
  verified: '2026-12-21'
- field: aka
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/Schematic/SCH__Maple_Eye_ESP32S3_Alef.pdf
  verified: '2026-12-21'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/esp32s3camlcd.json
  verified: '2026-12-21'
- field: module
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/BOM/Maple_Eye_ESP32S3_Alef.csv
  verified: '2026-12-21'
- field: module
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/Schematic/SCH__Maple_Eye_ESP32S3_Alef.pdf
  verified: '2026-12-21'
- field: flash_mb
  url: https://www.espressif.com/en/news/Maple_Eye_ESP32-S3
  verified: '2026-12-21'
- field: psram_mb
  url: https://www.espressif.com/en/news/Maple_Eye_ESP32-S3
  verified: '2026-12-21'
- field: usb.connector
  url: https://www.espressif.com/en/news/Maple_Eye_ESP32-S3
  verified: '2026-12-21'
- field: usb.connector
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/BOM/Maple_Eye_ESP32S3_Alef.csv
  verified: '2026-12-21'
- field: usb.bridge
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/Schematic/SCH__Maple_Eye_ESP32S3_Alef.pdf
  verified: '2026-12-21'
- field: power
  url: https://www.espressif.com/en/news/Maple_Eye_ESP32-S3
  verified: '2026-12-21'
- field: power
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/BOM/Maple_Eye_ESP32S3_Alef.csv
  verified: '2026-12-21'
- field: display
  url: https://www.espressif.com/en/news/Maple_Eye_ESP32-S3
  verified: '2026-12-21'
- field: extras
  url: https://www.espressif.com/en/news/Maple_Eye_ESP32-S3
  verified: '2026-12-21'
- field: extras
  url: https://github.com/AnalogLamb/Maple-Eye-ESP32S3-Alef/blob/766fad4d0af4840bf7eae62bb6ac852c310753bc/BOM/Maple_Eye_ESP32S3_Alef.csv
  verified: '2026-12-21'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/esp32s3camlcd.json
  verified: '2026-12-21'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/esp32s3camlcd.json
  verified: '2026-12-21'
---

# Maple Eye ESP32-S3

An ESP32-S3 AI camera board from AnalogLamb, built on an ESP32-S3-WROOM-1 module with 8 MB flash and 8 MB octal PSRAM. It carries an OV2640 2 MP camera, two 3.3 cm TFT LCDs (front and back, one picked by a switch), an I2S MEMS microphone, a 3-axis accelerometer, a microSD slot and a Li battery charger, and flashes over the ESP32-S3's native USB through a micro-USB port. Espressif's article lists it as compatible with the ESP32-S3-EYE and its ESP-WHO software.
