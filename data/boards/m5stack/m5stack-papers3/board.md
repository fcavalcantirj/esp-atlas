---
id: m5stack-papers3
type: board
brand: m5stack
name: PaperS3
seo_title: "PaperS3 \u2014 M5Stack 4.7in e-ink touch, ESP32-S3, 16MB flash"
aka:
- m5stack_papers3
soc: esp32-s3
flash_mb: 16
psram_mb: 8
display: 4.7in 960x540 e-ink EPD_ET047TC1 (16-level grayscale, touch)
power:
  battery_connector: true
  charging: true
dimensions_mm:
- 121.5
- 67.7
- 7.7
extras:
- sd-card
notes:
- 'Official page: "ESP32-S3R8@Xtensa® 32-bit LX7 dual-core processor, clock frequency
  240MHz", "16MB" flash, "8MB Octal" PSRAM (bare chip with in-package PSRAM, no WROOM
  module -> soc)'
- 'Display: 4.7-inch "touch e-ink screen (full screen) @ET047TC1 Resolution: 960x540
  pixels 16-level grayscale display" (pin map names the panel "EPD_ET047TC1")'
- 'Battery: "3.7V@1800mAh lithium battery" on a "HY1.25-2P" battery interface; charging
  "DC 5V@331.5mA"; ports: "HC1.25-4PLT (3v3 + GND + 2 x GPIO) peripheral interface",
  microSD; one physical button (power/reset/download)'
- USB connector type is not stated on the official page (omitted); the page lists
  USB OTG/CDC/MSC flashing (native ESP32-S3 USB)
- aka "m5stack_papers3" is the device token draftling uses for its release binaries
usb_serial: ch9102
getting_started: https://docs.m5stack.com/en/core/papers3
images:
  photo: https://m5stack.oss-cn-shenzhen.aliyuncs.com/resource/docs/products/core/PaperS3/4.webp
download_mode:
  mode: manual
  steps: Download Mode Connect the device to a computer via USB cable, long press
    the power button on the M5PaperS3, when the back status light flashes red, it
    indicates the device has entered download mode
sources:
- field: '*'
  url: https://docs.m5stack.com/en/core/papers3
  verified: '2026-09-07'
- field: aka
  url: https://github.com/clackups/draftling/releases/tag/v1.0.1
  verified: '2026-09-07'
- field: usb_serial
  url: https://docs.m5stack.com/en/core/papers3
  verified: '2026-09-11'
- field: getting_started
  url: https://docs.m5stack.com/en/core/papers3
  verified: '2026-09-11'
- field: images
  url: https://docs.m5stack.com/en/core/papers3
  verified: '2026-09-11'
- field: download_mode
  url: https://docs.m5stack.com/en/core/papers3
  verified: '2026-09-13'
---

# M5Stack PaperS3

A 4.7-inch touch e-ink handheld around an ESP32-S3R8 (16 MB flash, 8 MB PSRAM) with a 1800 mAh battery, microSD slot and one HC1.25-4P port.
