---
id: m5nanoc6
type: board
brand: m5stack
name: NanoC6
aka:
- m5stack_nanoc6
soc: esp32-c6
flash_mb: 4
psram_mb: 0
form_factor: m5-nano
price_tier: cheap
dimensions_mm:
- 23.5
- 12.0
- 9.5
usb:
  connector: usb-c
extras:
- rgb-led
io:
  gpio_free: 2
  power_out:
    rail_v:
    - 5
    rail_ma_max: 600
notes:
- ESP32-C6FH4; 4 MB flash
- WS2812 programmable RGB LED, IR transmitter, button on GPIO9, Grove interface, ceramic
  antenna, no onboard battery
- ESP32-C6 has no PSRAM interface at all (chip datasheet lists no PSRAM/external-RAM
  support)
- 'io.power_out QUOTED: vendor page states "Grove Maximum Output Current: DC 5V@600mA
  (depends on USB supply)"'
- 'io.gpio_free=2 DERIVED, not quoted (SPEC-io-power.md §5.3). The vendor pinmap page
  states only one user-facing expansion connector, the HY2.0-4P Grove port (G2, G1)
  -- the other named pins (G3/G20 IR, G19 RGB+EN, G9 button, G7 LED) are hard-consumed
  by onboard peripherals, not free header pins. Subtracting esp32-c6''s soc.reserved_pins
  that are exposed on the Grove pair -- strapping {8,9,10,11,15} and usb_flash_tied
  {12,13}, neither of which is G1 or G2 -- leaves both pads free: 2 - 0 = 2. Math
  not vendor-stated; verify before treating as exact.'
getting_started: https://docs.m5stack.com/en/core/M5NanoC6
images:
  photo: https://static-cdn.m5stack.com/resource/docs/products/core/M5NanoC6/img-9809b895-c90a-43d4-8f51-e0de80b60503.webp
download_mode:
  mode: manual
  steps: Press and hold the button on the front of the device, connect the device
    to a computer via a USB Type-C data cable, then release the button after the device
    is powered on. The device enters download mode
sources:
- field: '*'
  url: https://docs.m5stack.com/en/core/M5NanoC6
  verified: '2026-08-22'
- field: psram_mb
  url: https://documentation.espressif.com/esp32-c6_datasheet_en.html
  verified: '2026-08-24'
- field: io.power_out
  url: https://docs.m5stack.com/en/core/M5NanoC6
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://docs.m5stack.com/en/core/M5NanoC6
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: getting_started
  url: https://docs.m5stack.com/en/core/M5NanoC6
  verified: '2026-09-11'
- field: images
  url: https://docs.m5stack.com/en/core/M5NanoC6
  verified: '2026-09-11'
- field: download_mode
  url: https://docs.m5stack.com/en/core/M5NanoC6
  verified: '2026-12-26'
---

# NanoC6

23.5x12mm ESP32-C6 nano unit: programmable RGB LED, IR transmitter, Grove port, USB-C.
