---
id: lilygo-t-beam
type: board
brand: lilygo
name: T-Beam
aka:
- ttgo-t-beam
soc: esp32
flash_mb: 4
psram_mb: 8
form_factor: t-beam
price_tier: medium
usb:
  connector: micro-usb
  bridge: ch9102
usb_serial: ch9102
power:
  battery_connector: true
  charging: true
display: 0.96in OLED SSD1306
extras:
- lora
- gps
io:
  gpio_exposed: 13
  gpio_free: 0
notes:
- 4 MB flash, 8 MB PSRAM
- 'LoRa transceiver: SX1278 (433MHz) or SX1276 (868/915/923MHz), region-dependent
  SKU'
- 'GPS: NEO-6M module with onboard RTC crystal'
- 'Power management: AXP2101 PMU; USB Micro can power/charge an 18650 cell held in
  the onboard holder (battery not included)'
- Wi-Fi + Bluetooth 4.2; 3 buttons (Power/IO38/Reset)
- 'io.gpio_exposed=13 QUOTED: official "Pins Map" table lists every named GPIO with
  a per-row Free column -- {21,22,12,34,5,19,27,23,33,32,18,38,35} (SDA/SCL 21/22
  shared by I2C bus, OLED, and PMU). io.gpio_free=0 QUOTED: every row in that table
  has a cross mark in its Free column -- SDA/SCL consumed by the shared I2C bus (OLED SSD1306
  + AXP2101 PMU), GPIO12/34 by GNSS, GPIO5/19/27/23/33/32/18 by the LoRa radio, GPIO38
  by Button1, GPIO35 by the PMU IRQ line -- so no header pin is independently free;
  esp32''s soc.reserved_pins subtraction is moot since gpio_free is already 0 from
  the vendor table itself'
- usb_serial derived from usb.bridge (ch9102)
getting_started: https://lilygo.cc/products/t-beam
images:
  photo: https://lilygo.cc/cdn/shop/files/Q408-LILYGO-T-Beam_6.jpg
platformio_definitions:
- id: ttgo-t-beam
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 1d69e2a6f121aefea8427911660acc45a3d7aec45c44098cfed28b8679f25297
- id: ttgo-t-beam
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: f95626428598768321686560f9cb2059eb523ea84936c20a658ab1def7c0ad56
sources:
- field: '*'
  url: https://www.lilygo.cc/products/t-beam
  verified: '2026-08-22'
- field: io.gpio_exposed
  url: https://github.com/Xinyuan-LilyGO/LilyGo-LoRa-Series/blob/master/docs/en/t_beam/t_beam_hw.md
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://github.com/Xinyuan-LilyGO/LilyGo-LoRa-Series/blob/master/docs/en/t_beam/t_beam_hw.md
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/ttgo-t-beam.json
  verified: '2026-09-07'
- field: usb_serial
  url: https://www.lilygo.cc/products/t-beam
  verified: '2026-09-07'
- field: getting_started
  url: https://lilygo.cc/products/t-beam
  verified: '2026-09-11'
- field: images
  url: https://lilygo.cc/products/t-beam
  verified: '2026-09-12'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/ttgo-t-beam.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/ttgo-t-beam.json
  verified: '2026-12-18'
---

# T-Beam

ESP32 board with an SX1276/SX1278 LoRa transceiver and a NEO-6M GPS module, a 0.96in SSD1306 OLED display, and an AXP2101 PMU that charges an 18650 cell over Micro-USB.
