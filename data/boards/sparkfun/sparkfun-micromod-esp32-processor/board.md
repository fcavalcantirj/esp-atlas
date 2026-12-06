---
id: sparkfun-micromod-esp32-processor
type: board
brand: sparkfun
name: SparkFun MicroMod ESP32 Processor
aka:
- esp32micromod
- sparkfun_esp32micromod
soc: esp32
flash_mb: 16
psram_mb: 0
form_factor: micromod
price_tier: cheap
dimensions_mm:
- 22.0
- 22.0
usb:
  connector: none
io:
  gpio_exposed: 13
notes:
- ESP32-D0WDQ6-V3; 16 MB flash
- ESP32-D0WDQ6-V3 chip variant has no PSRAM per Espressif's ESP32 series ordering
  table
- M.2-style MicroMod edge connector; requires a MicroMod carrier board (not sold with
  one). USB is routed through MicroMod connector pads to the carrier board rather
  than exposed on the processor board itself
- Onboard status LED and 2.4GHz WiFi/BLE antenna
- 'io.gpio_exposed=13 QUOTED: vendor hookup guide states "The MicroMod connector supports
  a total of 12 general purpose IO pins, 7 of which are used on the ESP32 Processor,
  on top of the 6 dedicated pins" -- 7 general-purpose + 6 dedicated = 13, summing
  the two vendor-stated integers directly (no estimation)'
- 'io.gpio_free intentionally OMITTED: this is a MicroMod M.2-style edge-card processor
  board with no standalone header -- its pins land on a card-edge connector meant
  to mate with a separate MicroMod carrier board, not a breadboard-style GPIO header
  a user can wire into directly. gpio_free presumes a usable header; it does not apply
  here'
getting_started: https://learn.sparkfun.com/tutorials/micromod-esp32-processor-board-hookup-guide
images:
  pinout: https://cdn.sparkfun.com/assets/learn_tutorials/1/2/0/8/MicroModESP32ProcessorBoard_a.png
  photo: https://www.sparkfun.com/media/catalog/product/1/6/16781-SparkFun_MicroMod_ESP32_Processor-01.jpg
platformio_definitions:
- id: sparkfun_esp32micromod
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 3f9e7b10763a35475c56c2539bd7650cfe6ce068480a798b3ae244389d8a3aff
- id: sparkfun_esp32micromod
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: d9c777fcf3961cad56a6cdbe1b1d1eb7de5a546fa7920fe570ae3d359e5a63cc
sources:
- field: '*'
  url: https://www.sparkfun.com/sparkfun-micromod-esp32-processor.html
  verified: '2026-08-22'
- field: dimensions_mm
  url: https://learn.sparkfun.com/tutorials/micromod-esp32-processor-board-hookup-guide/all
  verified: '2026-08-22'
- field: psram_mb
  url: https://documentation.espressif.com/esp32_datasheet_en.html
  verified: '2026-08-24'
- field: io.gpio_exposed
  url: https://learn.sparkfun.com/tutorials/micromod-esp32-processor-board-hookup-guide/hardware-overview
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/sparkfun_esp32micromod.json
  verified: '2026-09-07'
- field: getting_started
  url: https://learn.sparkfun.com/tutorials/micromod-esp32-processor-board-hookup-guide
  verified: '2026-09-13'
- field: images.pinout
  url: https://cdn.sparkfun.com/assets/learn_tutorials/1/2/0/8/MicroModESP32ProcessorBoard_a.png
  verified: '2026-09-30'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/sparkfun_esp32micromod.json
  verified: '2026-11-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/sparkfun_esp32micromod.json
  verified: '2026-11-22'
- field: images
  url: https://www.sparkfun.com/sparkfun-micromod-esp32-processor.html
  verified: '2026-12-06'
---

# SparkFun MicroMod ESP32 Processor

An ESP32-D0WDQ6-V3 processor board in SparkFun's MicroMod form factor: a small M.2-keyed edge-connector module meant to plug into a MicroMod carrier board rather than be used standalone. 16 MB flash, dual-core LX6 up to 240MHz, WiFi + Bluetooth.
