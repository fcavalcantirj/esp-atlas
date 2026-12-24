---
id: esp32-p4x-function-ev-board
type: board
brand: espressif
name: ESP32-P4X-Function-EV-Board
aka:
- esp32-p4_r3-evboard
- ESP32-P4 Function EV Board v1.6 (rev.301)
soc: esp32-p4
flash_mb: 16
psram_mb: 32
form_factor: devkit
usb:
  connector: usb-c
  bridge: native
extras:
- ethernet
- rj45
- sd-card
- mic
- speaker-out
- audio-codec-es8311
io:
  gpio_pins:
  - 2
  - 3
  - 4
  - 5
  - 6
  - 7
  - 8
  - 20
  - 21
  - 22
  - 23
  - 26
  - 27
  - 32
  - 33
  - 36
  - 37
  - 38
  - 46
  - 47
  - 48
  - 53
  - 54
notes:
- Per its user guide, the difference from the ESP32-P4-Function-EV-Board (which Espressif
  lists under EOL Boards) is that the main chip has been upgraded to the ESP32-P4
  chip revision v3.1 or later; the older board's guide sends chip revision v3.x users
  to this board's guide. The PlatformIO (pioarduino) definition esp32-p4_r3-evboard
  names it ESP32-P4 Function EV Board v1.6 (rev.301); the guide's isometric and front
  photos are the v1.6 images
- With the ESP32-P4 chip revision v3.1 the board does not support Secure Download;
  the user guide says not to enable Secure Download Mode (ESP32-P4 Series SoC Errata,
  ROM-770)
- Wireless comes from an onboard ESP32-C6-MINI-1 module (2.4 GHz Wi-Fi 6 & Bluetooth
  5 LE), with its own programming connector for ESP-Prog or other UART tools
- 'Three USB Type-C ports plus one USB Type-A: USB Serial/JTAG port (recommended for
  flashing and debugging), USB Full-speed port, and a USB 2.0 Type-C port wired to
  the P4''s USB 2.0 OTG High-Speed interface (device role); the USB 2.0 Type-A port
  shares that High-Speed interface in host role (up to 500 mA via a TPS2051C switch)
  and the two cannot be used simultaneously'
- 'Onboard: RJ45 10/100 Mbps Ethernet via an IP101GR Ethernet PHY on the P4 EMAC RMII
  interface, MicroSD slot (4-bit mode), microphone, ES8311 audio codec, NS4150B 3
  W class-D amplifier driving a speaker output port (4 ohm, 3 W, 2.00 mm pitch), MIPI
  CSI and MIPI DSI 15-pin 1.0 mm FPC connectors, power switch, BOOT and Reset buttons'
- The package includes a 7-inch 1024 x 600 capacitive touch LCD with an LCD adapter
  board and a 2MP MIPI CSI camera with a camera adapter board; the LCD adapter uses
  J1 GPIO27 (RST_LCD) and GPIO26 (PWM) by default
- 'J1 header pins NC(0), NC(1) and NC(45) are excluded from gpio_pins: GPIO0/GPIO1
  need the XTAL_32K function disabled (move R61/R59 to R199/R197) and GPIO45 needs
  the SD_PWRn function disabled (move R231 to R100)'
- The onboard SPI flash runs at a maximum clock of 80 MHz by default and does not
  support auto suspend; LDO_VO3/LDO_VO4 power on-board VDD domains and must be configured
  in software
download_mode:
  mode: manual
  steps: Press the Reset Button while holding down the Boot Button to reset ESP32-P4
    and enter firmware download mode
  note: Firmware can then be downloaded to SPI flash via the USB Serial/JTAG Port,
    the port the user guide recommends for flashing and debugging
usb_serial: native-usb-serial-jtag
getting_started: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
images:
  photo: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/_images/esp32-p4x-function-ev-board-isometric_v1.6.png
platformio_definitions:
- id: esp32-p4_r3-evboard
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 0535d5fd41d734b6ab790aa662bf05348b44f0d6e30fc08ed40ea1d5253222aa
sources:
- field: '*'
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: name
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/esp32-p4_r3-evboard.json
  verified: '2026-12-22'
- field: soc
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: flash_mb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: psram_mb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: usb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: extras
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: io.gpio_pins
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: download_mode
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: usb_serial
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: getting_started
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: images
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: notes
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4x-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: notes
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4-function-ev-board/user_guide.html
  verified: '2026-12-22'
- field: notes
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/esp32-p4_r3-evboard.json
  verified: '2026-12-22'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/esp32-p4_r3-evboard.json
  verified: '2026-12-24'
---

# ESP32-P4X-Function-EV-Board

Espressif's ESP32-P4 multimedia devkit built on ESP32-P4 chip revision v3.1 or later: 16 MB SPI flash and 32 MB PSRAM, an ESP32-C6-MINI-1 module for Wi-Fi 6/BLE, MIPI CSI/DSI connectors, 10/100 Ethernet, MicroSD, an ES8311 audio path and native USB Serial/JTAG flashing. It differs from the ESP32-P4-Function-EV-Board (listed by Espressif under EOL boards) by its newer chip revision, and is a different board from the ESP32-P4X-C5-Function-EV-Board.
