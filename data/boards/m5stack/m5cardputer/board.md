---
id: m5cardputer
type: board
brand: m5stack
name: Cardputer
aka:
- m5stack_cardputer
soc: esp32-s3
flash_mb: 8
psram_mb: 0
form_factor: m5-cardputer
price_tier: medium
dimensions_mm:
- 84.0
- 54.0
- 19.7
usb:
  bridge: native
usb_serial: native-usb-serial-jtag
power:
  battery_connector: true
  charging: true
display: 1.14in 240x135 ST7789V2
extras:
- sd-card
- mic
- speaker
io:
  gpio_exposed: 2
  gpio_free: 2
notes:
- ESP32-S3FN8; 8 MB flash, no PSRAM
- 56-key QWERTY keyboard (4x14), SPM1423 MEMS mic, NS4168 8ohm/1W I2S speaker, IR
  emitter, microSD slot, 120mAh internal battery plus 1400mAh base battery; physical
  USB connector type not specified on the official page (omitted) — page lists "USB
  OTG, USB Serial/JTAG" (native ESP32-S3 USB, no separate bridge chip)
- 'io.gpio_exposed=2 COUNTED: the only user-accessible header is the "HY2.0-4P port
  for connecting and expanding I2C sensors"; the page''s HY2.0-4P pinout table maps
  Yellow to G2 and White to G1 (Black GND, Red 5V) = {1,2}. Every other pin on the
  page (mic G46/G43, microSD G12/G14/G40/G39, display G38/G33/G34/G35/G36/G37, keyboard
  matrix G3-G15, speaker/IR G41/G42/G43/G44, boot button G0) is hard-wired to an onboard
  peripheral, not header-exposed. io.gpio_free=2 DERIVED: subtracting esp32-s3''s
  soc.reserved_pins (strapping {0,3,45,46}, usb_flash_tied {19,20,35,36,37}) -- neither
  G1 nor G2 falls in either set -- gives 2 - 0 = 2. No max Grove/rail output current
  stated on this page, so power_out is omitted.'
- usb_serial derived from usb.bridge (native) + soc usb.type otg-full-speed + serial-jtag
getting_started: https://docs.m5stack.com/en/core/Cardputer
images:
  photo: https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/481/K132-main-pictures_01.jpg
download_mode:
  mode: manual
  steps: Set the side power switch on the Cardputer to the OFF position. Before powering
    on, press and hold the G0 button while connecting the device to a computer via
    a USB Type-C data cable. Release the button after the device is powered on; the
    device enters download mode
sources:
- field: '*'
  url: https://docs.m5stack.com/en/core/Cardputer
  verified: '2026-08-22'
- field: io.gpio_exposed
  url: https://docs.m5stack.com/en/core/Cardputer
  verified: '2026-08-26'
- field: io.gpio_free
  url: https://docs.m5stack.com/en/core/Cardputer
  verified: '2026-08-26'
- field: aka
  url: https://raw.githubusercontent.com/espressif/arduino-esp32/6048a624f084ea7f645384fd91c57f43e633875d/boards.txt
  verified: '2026-09-07'
- field: usb_serial
  url: https://docs.m5stack.com/en/core/Cardputer
  verified: '2026-09-07'
- field: getting_started
  url: https://docs.m5stack.com/en/core/Cardputer
  verified: '2026-09-11'
- field: images
  url: https://docs.m5stack.com/en/core/Cardputer
  verified: '2026-09-11'
- field: download_mode
  url: https://docs.m5stack.com/en/core/Cardputer
  verified: '2026-12-31'
---

# Cardputer

84x54mm ESP32-S3 pocket computer: QWERTY keyboard, 1.14in display, mic, speaker, IR emitter, microSD, dual built-in batteries.
