---
id: romeo-esp32-s3
type: board
brand: dfrobot
name: DFRobot Romeo ESP32-S3
aka:
- DFR0994
- Romeo ESP32-S3 Robot Development Board
soc: esp32-s3
flash_mb: 16
psram_mb: 8
usb:
  connector: usb-c
extras:
- camera
- sd-card
io:
  gpio_exposed: 27
notes:
- 'Module: the product page states the board "incorporates the ESP32-S3-WROOM-1U-N16R8
  module, which boasts a built-in 16MB Flash and 8MB PSRAM"'
- 'Motor driver: "A four-channel 2.5A high-current H-bridge motor driver", "Supporting
  both PH/EN control mode and PWM control mode" (PMODE jumper selects the mode)'
- 'Power inputs per the wiki spec table: Type-C 5V, VIN 7-24V (MCU system power),
  VM 5-24V (motor power); JP1 jumper shares one supply between controller and motor'
- 'Camera: DVP camera interface onboard; the shipping list reads "OV2640 or OV3660
  camera x1 (randomly shipped)"'
- 'io.gpio_exposed=27 QUOTED: product page states "Digital I/O x27"'
- 'Dimensions omitted: the vendor spec states "25.4x60mm/2.95x3.54”", whose metric
  and inch figures disagree'
getting_started: https://wiki.dfrobot.com/dfr0994
images:
  photo: https://dfimg.dfrobot.com/enshop/DFR0994/DFR0994_Main_01_1200x630.jpg.webp
download_mode:
  mode: manual
  steps: Press Boot, press RST and release both, then try burning again
sources:
- field: '*'
  url: https://wiki.dfrobot.com/dfr0994
  verified: '2026-12-16'
- field: '*'
  url: https://www.dfrobot.com/product-2743.html
  verified: '2026-12-16'
- field: io.gpio_exposed
  url: https://www.dfrobot.com/product-2743.html
  verified: '2026-12-16'
- field: getting_started
  url: https://wiki.dfrobot.com/dfr0994
  verified: '2026-12-16'
- field: images
  url: https://wiki.dfrobot.com/dfr0994
  verified: '2026-12-16'
- field: download_mode
  url: https://wiki.dfrobot.com/dfr0994
  verified: '2026-12-31'
---

# DFRobot Romeo ESP32-S3

Robotics controller (DFRobot SKU DFR0994) built on the ESP32-S3-WROOM-1U-N16R8 module (16 MB flash, 8 MB PSRAM), with a four-channel 2.5 A H-bridge motor driver, USB-C, GDI display and DVP camera connectors, a USB port for peripherals and a MicroSD slot.
