---
id: esp32-s3-usb-otg
type: board
brand: espressif
name: ESP32-S3-USB-OTG
soc: esp32-s3
flash_mb: 8
psram_mb: 0
form_factor: devkit
usb:
  connector: micro-usb
  bridge: cp2102n
power:
  charging: true
display: 1.3in SPI LCD (ST7789 controller), mounted on the ESP32-S3-USB-OTG_SUB subboard
extras:
- sd-card
io:
  gpio_exposed: 6
  gpio_pins:
  - 3
  - 26
  - 45
  - 46
  - 47
  - 48
notes:
- 'Onboard module per the user guide: "ESP32-S3-MINI-1-N8 module, with built-in 8 MB
  flash"; the ordering table lists one part number, ESP32-S3-USB-OTG, with the ESP32-S3-MINI-1
  and 8 MB flash'
- No ESP32-S3-MINI-1 module record exists yet, so the board references the esp32-s3
  SoC; psram_mb 0 is read from the ESP32-S3-MINI-1/1U datasheet series table, which
  lists no PSRAM for ESP32-S3-MINI-1-N8 (the -N4R2 version is the one with 2 MB PSRAM)
- 'Three USB ports: a USB_HOST Type-A female port and a USB_DEV Type-A male port, both
  wired to the ESP32-S3''s own USB (GPIO19/GPIO20) through a USB switch IC selected
  by USB_SEL (GPIO18, pulled low by default, which connects USB_DEV), and a Micro-USB
  USB-to-UART port for power, flashing and serial communication'
- usb.bridge and usb_serial are read from the schematic, which places a CP2102N-A02-GQFN28
  on the USB-to-UART port; the user guide does not name the bridge chip
- 'USB HOST port power: "The power supply voltage is 5 V and the maximum current is
  500 mA", from USB_DEV (DEV_VBUS_EN, GPIO12) or from the battery through a boost circuit
  (BOOST_EN, GPIO13); a MIC2005A current-limiting IC is enabled by GPIO17'
- 'Battery: solder joints on the back for a 1-Serial lithium battery (3.7 V ~ 4.2 V)
  with a Power Switch; no battery connector is described (power.battery_connector omitted).
  The charging IC charges it from the USB_DEV port; "The charging current is 212.7 mA."'
- 'Buttons and LEDs: the top-view table names MENU, UP+, DW-, Boot and Reset buttons;
  the function pin table assigns BUTTON_OK to GPIO0, BUTTON_MENU to GPIO14, BUTTON_UP
  to GPIO10 and BUTTON_DW to GPIO11 (low level when pressed), LED_GREEN to GPIO15 and
  LED_YELLOW to GPIO16 (lit at high level)'
- 'LCD pins: LCD_DC GPIO4, LCD_EN GPIO5, LCD_SCLK GPIO6, LCD_SDA GPIO7, LCD_RET GPIO8,
  LCD_BL GPIO9 (backlight); micro SD card on GPIO33, GPIO34, GPIO36, GPIO37 and GPIO38,
  SDIO or SPI mode'
- io.gpio_pins are the six Free Pins of the user guide's Extended pin table (FREE_1
  to FREE_6, "Idle, can be customized"); gpio_free is not stated and not derived here
- Resolution of the LCD and board dimensions are not stated in the user guide (omitted)
download_mode:
  mode: manual
  steps: Holding down Boot and then pressing Reset initiates Firmware Download mode
    for downloading firmware through the serial port
  note: Flash through the Micro-USB USB-to-UART interface (the USB-to-UART bridge),
    not the Type-A ports
usb_serial: cp2102n
getting_started: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
images:
  photo: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/_images/pic_product_esp32_s3_otg.png
sources:
- field: '*'
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: flash_mb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: psram_mb
  url: https://www.espressif.com/sites/default/files/documentation/esp32-s3-mini-1_mini-1u_datasheet_en.pdf
  verified: '2026-12-27'
- field: usb
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: usb
  url: https://dl.espressif.com/dl/schematics/SCH_ESP32-S3_USB_OTG.pdf
  verified: '2026-12-27'
- field: power
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: display
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: extras
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: io.gpio_exposed
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: io.gpio_pins
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: notes
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: notes
  url: https://dl.espressif.com/dl/schematics/SCH_ESP32-S3_USB_OTG.pdf
  verified: '2026-12-27'
- field: notes
  url: https://www.espressif.com/sites/default/files/documentation/esp32-s3-mini-1_mini-1u_datasheet_en.pdf
  verified: '2026-12-27'
- field: download_mode
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: usb_serial
  url: https://dl.espressif.com/dl/schematics/SCH_ESP32-S3_USB_OTG.pdf
  verified: '2026-12-27'
- field: getting_started
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
- field: images
  url: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-usb-otg/user_guide.html
  verified: '2026-12-27'
---

# ESP32-S3-USB-OTG

Espressif's USB-OTG development board: an ESP32-S3-MINI-1-N8 module (8 MB flash) whose native USB is
switched between a USB Type-A host port and a USB Type-A device port, a Micro-USB port with a CP2102N
USB-to-UART bridge for flashing, a 1.3-inch ST7789 SPI LCD on a subboard, a micro SD card slot and a
lithium battery charging circuit.
