---
id: esp32-pico-devkitm-2
type: board
brand: espressif
name: ESP32-PICO-DevKitM-2
soc: esp32
flash_mb: 8
psram_mb: 2
form_factor: devkit
usb:
  connector: micro-usb
  bridge: cp2102n
io:
  gpio_free: 16
  gpio_pins:
  - 0
  - 1
  - 2
  - 3
  - 4
  - 5
  - 7
  - 8
  - 12
  - 13
  - 14
  - 15
  - 19
  - 20
  - 21
  - 22
  - 25
  - 26
  - 27
  - 32
  - 33
  - 34
  - 35
  - 36
  - 37
  - 38
  - 39
notes:
- 'Built around the ESP32-PICO-MINI-02 module (the user guide also allows the board with
  ESP32-PICO-MINI-02U soldered); the ordering table lists one variant, ESP32-PICO-DevKitM-2
  with ESP32-PICO-MINI-02, 8 MB flash, 2 MB PSRAM, PCB on-board antenna'
- 'Distinct from ESP32-PICO-KIT (catalogued as esp32-pico-kit), which is built on the
  ESP32-PICO-D4 SiP'
- 'USB-to-UART bridge is a CP2102N (up to 3 Mbps) behind a Micro-B USB port that powers
  the board and carries communication; a red 5V Power On LED; BOOT and EN buttons'
- 'Power from the Micro USB port (default), the 5V/GND header pins or the 3V3/GND header
  pins; the three options are mutually exclusive, and the guide warns to use one and
  only one of them'
- 'Two rows of 18 x 0.1 in header pads, populated with male pin headers by default'
- 'GPIO32/GPIO33 double as the 32.768 kHz crystal oscillator input/output; MTDI (GPIO12)
  should be pulled down during power-on reset because the embedded SPI flash runs at 3.3 V'
- 'The ESP32-PICO-MINI-02 module datasheet marks the module Not Recommended For New
  Designs (NRND)'
- 'io.gpio_free=16 DERIVED, not quoted (SPEC-io-power.md §5.3). The user guide''s Header
  J2 and J3 tables break out 27 GPIO pads (GPIO 0-5, 7, 8, 12-15, 19-22, 25-27, 32-39).
  Subtracting esp32''s soc.reserved_pins that are exposed -- strapping {0,2,5,12,15} (5),
  input_only {34,35,36,39} (4), and usb_flash_tied {7,8} exposed out of {6,7,8,9,10,11}
  (2) -- gives 27 - 5 - 4 - 2 = 16. Math not vendor-stated; verify before treating as
  exact.'
download_mode:
  mode: manual
  steps: Holding down Boot and then pressing EN initiates Firmware Download mode for
    downloading firmware through the serial port
usb_serial: cp2102n
getting_started: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
images:
  photo: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/_images/esp32-pico-devkitm-2-overview.png
  pinout: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/_images/esp32-pico-devkitm-2-pinout.png
sources:
- field: '*'
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: soc
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: flash_mb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: psram_mb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: usb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: usb_serial
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: io.gpio_pins
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: io.gpio_free
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: download_mode
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: getting_started
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: images
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: notes
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-pico-devkitm-2/user_guide.html
  verified: '2026-12-25'
- field: notes
  url: https://www.espressif.com/sites/default/files/documentation/esp32-pico-mini-02_datasheet_en.pdf
  verified: '2026-12-25'
---

# ESP32-PICO-DevKitM-2

Small ESP32-PICO-MINI-02 board (8 MB flash, 2 MB PSRAM) with a Micro-B USB port behind a CP2102N
USB-to-UART bridge.
