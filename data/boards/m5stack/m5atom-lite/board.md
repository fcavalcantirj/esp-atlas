---
id: m5atom-lite
type: board
brand: m5stack
name: Atom-Lite
aka:
- m5stack_atom
soc: esp32
flash_mb: 4
psram_mb: 0
form_factor: m5-atom
price_tier: cheap
dimensions_mm:
- 24.0
- 24.0
- 9.5
usb:
  connector: usb-c
extras:
- rgb-led
io:
  gpio_exposed: 6
  gpio_free: 6
notes:
- ESP32-PICO-D4; 4 MB flash
- SK6812 3535 programmable RGB LED, IR transmitter, customizable button, 2.4G 3D antenna,
  Grove/HY2.0 expansion, no onboard battery
- ESP32-PICO-D4 is a SiP module with only in-package flash; it has no integrated PSRAM
  (only pins to attach external PSRAM, unused here)
- 'io.gpio_exposed=6 QUOTED: vendor Specifications table states "PIN Interface: G19,
  G21, G22, G23, G25, G33"'
- io.gpio_free=6 DERIVED, not quoted (SPEC-io-power.md §5.3). Exposed pads {G19,G21,G22,G23,G25,G33}
  (6, quoted from vendor PIN Interface spec row). Subtracting esp32's soc.reserved_pins
  that are exposed -- strapping {0,2,5,12,15} (0 exposed), input_only {34,35,36,39}
  (0 exposed), usb_flash_tied {6,7,8,9,10,11} (0 exposed) -- gives 6 - 0 - 0 - 0 =
  6.
getting_started: https://docs.m5stack.com/en/core/ATOM%20Lite
images:
  photo: https://static-cdn.m5stack.com/resource/docs/products/core/ATOM Lite/img-b87e8051-87c6-41d7-a710-eb27f62eb785.webp
  pinout: https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/673/C008_PinMap_01.jpg
platformio_definitions:
- id: m5stack-atom
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: 9a0750a8c6164f6751249a32b24ca8b250bc888d0345aebad5200a23b8019247
- id: m5stack-atom
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 1b725ad594afe6aabded3997506954095cf883e66f78530bf0bdd1a277815971
usb_serial: other
sources:
- field: '*'
  url: https://docs.m5stack.com/en/core/ATOM%20Lite
  verified: '2026-08-22'
- field: psram_mb
  url: https://documentation.espressif.com/esp32-pico_series_datasheet_en.html
  verified: '2026-08-24'
- field: io.gpio_exposed
  url: https://docs.m5stack.com/en/core/ATOM%20Lite
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://docs.m5stack.com/en/core/ATOM%20Lite
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/m5stack-atom.json
  verified: '2026-09-07'
- field: getting_started
  url: https://docs.m5stack.com/en/core/ATOM%20Lite
  verified: '2026-09-11'
- field: images
  url: https://docs.m5stack.com/en/core/ATOM%20Lite
  verified: '2026-09-11'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/m5stack-atom.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/m5stack-atom.json
  verified: '2026-12-18'
- field: usb_serial
  url: https://docs.m5stack.com/en/core/ATOM%20Lite
  verified: '2026-12-31'
---

# Atom-Lite

24x24mm ESP32-PICO atom unit: programmable RGB LED, IR transmitter, Grove port, USB-C.
