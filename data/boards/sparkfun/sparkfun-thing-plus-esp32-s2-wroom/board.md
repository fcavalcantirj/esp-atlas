---
id: sparkfun-thing-plus-esp32-s2-wroom
type: board
brand: sparkfun
name: SparkFun Thing Plus - ESP32-S2 WROOM
aka:
- ESP32S2_THING_PLUS
- sparkfun_esp32s2_thing_plus
soc: esp32-s2
flash_mb: 4
psram_mb: 0
form_factor: thing-plus
price_tier: medium
dimensions_mm:
- 64.77
- 22.86
usb:
  connector: usb-c
power:
  battery_connector: true
  charging: true
extras:
- qwiic
io:
  gpio_exposed: 21
  gpio_free: 21
notes:
- ESP32-S2 WROOM module; 4 MB flash
- Battery charging via onboard MCP73831 charger, JST connector for single-cell LiPo
- ESP32-S2 omits Bluetooth and 5GHz WiFi; WiFi 802.11b/g/n only
- Thing Plus form factor is pin-compatible with the Adafruit Feather footprint
- ESP32-S2-WROOM (as opposed to -WROVER) has no PSRAM, per Espressif's ESP32-S2-WROOM
  datasheet
- 'io.gpio_exposed=21 QUOTED: vendor hookup guide hardware overview states "There
  are 21 I/O pins broken out on this board, with 8 I/O pads on the back of the board"
  -- the 21 front-header count is used; the 8 back pads are not header pins and are
  not added in'
- 'io.gpio_free=21 DERIVED: the vendor''s own graphical datasheet enumerates the 21
  front-header GPIOs by number (1,2,4,6,8,10,11,12,13 on the left header; 3,34,33,37,35,36,5,7,9,14,18,17
  on the right), matching the "21" front-header count exactly. Of esp32-s2''s soc.reserved_pins,
  strapping 0/45/46 are not on this header; input_only 46 is not on this header; usb_flash_tied
  19/20 are not on this header (both consumed internally by the native USB-C port)
  -- none of the reserved pins are exposed, so no subtraction applies: 21 - 0 = 21'
getting_started: https://learn.sparkfun.com/tutorials/esp32-s2-thing-plus-hookup-guide
images:
  pinout: https://cdn.sparkfun.com/assets/learn_tutorials/1/6/6/0/ESP32-S2_thing_plus_graphical_datasheet.png
  photo: https://www.sparkfun.com/media/catalog/product/1/7/17743-SparkFun_Thing_Plus_-_ESP32-S2_WROOM-01.jpg
platformio_definitions:
- id: sparkfun_esp32s2_thing_plus
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 2a2ebefe666f3cdce147a85c71bae5d73d9eea8f7731bb593f55210ffef2b59c
- id: sparkfun_esp32s2_thing_plus
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 6d442b2f09626bc414a0d63b17d8c903779630e3dbd7bb39bae4f41f1f428983
sources:
- field: '*'
  url: https://www.sparkfun.com/sparkfun-thing-plus-esp32-s2-wroom.html
  verified: '2026-08-22'
- field: dimensions_mm
  url: https://learn.sparkfun.com/tutorials/esp32-s2-thing-plus-hookup-guide/all
  verified: '2026-08-22'
- field: psram_mb
  url: https://documentation.espressif.com/esp32-s2-wroom_esp32-s2-wroom-i_datasheet_en.html
  verified: '2026-08-24'
- field: io.gpio_exposed
  url: https://learn.sparkfun.com/tutorials/esp32-s2-thing-plus-hookup-guide/hardware-overview
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://cdn.sparkfun.com/assets/d/b/4/3/e/graphical_datasheet_ESP32-S2_thing_plus.pdf
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/sparkfun_esp32s2_thing_plus.json
  verified: '2026-09-07'
- field: getting_started
  url: https://learn.sparkfun.com/tutorials/esp32-s2-thing-plus-hookup-guide
  verified: '2026-09-13'
- field: images.pinout
  url: https://cdn.sparkfun.com/assets/learn_tutorials/1/6/6/0/ESP32-S2_thing_plus_graphical_datasheet.png
  verified: '2026-09-30'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/sparkfun_esp32s2_thing_plus.json
  verified: '2026-11-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/sparkfun_esp32s2_thing_plus.json
  verified: '2026-11-22'
- field: images
  url: https://www.sparkfun.com/sparkfun-thing-plus-esp32-s2-wroom.html
  verified: '2026-12-06'
---

# SparkFun Thing Plus - ESP32-S2 WROOM

Feather-footprint-compatible ESP32-S2 board with USB-C, Qwiic connector, and onboard LiPo charging. The single-core ESP32-S2 module trades Bluetooth and 5GHz WiFi for extra security features (AES-XTS flash/RAM encryption, RSA-PSS secure boot) and native USB.
