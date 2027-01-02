---
id: heltec-wifi-lora-32
type: board
brand: heltec
name: WiFi LoRa 32 (V1)
soc: esp32
flash_mb: 4
form_factor: heltec
usb:
  bridge: cp2102
usb_serial: cp2102
power:
  charging: true
display: 0.96in OLED
extras:
- lora
notes:
- The original WiFi LoRa 32. Heltec's hardware update log lists V1 as "First release"
  ("2017-6-1 public sale"); its V2 entry reads "4MB (32M-bits) FLASH upgrade to 8MB
  (64M-bits) FLASH" and "Use 40MHz HSE (V1 use 26MHz)"
- Heltec's V1 schematics, titled "ESP32 & 0.96 Inch OLED display", show a bare ESP32
  with an external "W25Q32FVSS" SPI flash, a "CP2102" USB-to-UART bridge and an "MCP73831"
  charger in its "Charging circuit"
- Two radio variants share this board - the 868-915 version schematic carries an "SX1276"
  LoRa transceiver, the 433, 470-510 version schematic an "SX1278"
- Distinct from the WiFi LoRa 32 V2 (8 MB flash, 40 MHz crystal, per the same update
  log) and V2.1 (the log's next revision, with a changed RF switch), from the ESP32-S3
  WiFi LoRa 32 (V3), catalogued as heltec-wifi-lora-32-v3, and from the V4, catalogued
  as heltec-wifi-lora-32-v4
- The V1 pinout diagram marks the pins used by the on-board OLED (GPIO4 OLED_SDA,
  GPIO15 OLED_SCL, GPIO16 OLED_RST) and LoRa radio (GPIO5 LoRa_SCK, GPIO18 LoRa_CS,
  GPIO19 LoRa_MISO, GPIO27 LoRa_MOSI, GPIO14 LoRa_RST, GPIO26 LoRa_DIO0, GPIO33 LoRa
  DIO1, GPIO32 LoRa DIO2)
- usb_serial derived from usb.bridge (cp2102)
getting_started: https://docs.heltec.org/en/node/esp32/wifi_lora_32/index.html
sources:
- field: '*'
  url: https://resource.heltec.cn/download/WiFi_LoRa_32/V1/WIFI_LoRa_32(868-915version)Schematic_diagram.PDF
  verified: '2027-01-02'
- field: flash_mb
  url: https://docs.heltec.org/en/node/esp32/wifi_lora_32/hardware_update_log.html
  verified: '2027-01-02'
- field: usb.bridge
  url: https://resource.heltec.cn/download/WiFi_LoRa_32/V1/WIFI_LoRa_32(868-915version)Schematic_diagram.PDF
  verified: '2027-01-02'
- field: usb_serial
  url: https://resource.heltec.cn/download/WiFi_LoRa_32/V1/WIFI_LoRa_32(868-915version)Schematic_diagram.PDF
  verified: '2027-01-02'
- field: power.charging
  url: https://resource.heltec.cn/download/WiFi_LoRa_32/V1/WIFI_LoRa_32(868-915version)Schematic_diagram.PDF
  verified: '2027-01-02'
- field: display
  url: https://resource.heltec.cn/download/WiFi_LoRa_32/V1/WIFI_LoRa_32(868-915version)Schematic_diagram.PDF
  verified: '2027-01-02'
- field: extras
  url: https://resource.heltec.cn/download/WiFi_LoRa_32/V1/WIFI_LoRa_32(868-915version)Schematic_diagram.PDF
  verified: '2027-01-02'
- field: extras
  url: https://resource.heltec.cn/download/WiFi_LoRa_32/V1/WIFI_LoRa_32(433_470-510%20version)Schematic_diagram.PDF
  verified: '2027-01-02'
- field: notes
  url: https://docs.heltec.org/en/node/esp32/wifi_lora_32/hardware_update_log.html
  verified: '2027-01-02'
- field: notes
  url: https://resource.heltec.cn/download/WiFi_LoRa_32/WIFI_LoRa_32_V1.pdf
  verified: '2027-01-02'
- field: getting_started
  url: https://docs.heltec.org/en/node/esp32/wifi_lora_32/index.html
  verified: '2027-01-02'
---

# WiFi LoRa 32 (V1)

Heltec's original WiFi LoRa 32 (2017): a bare ESP32 with 4 MB of external flash, an SX1276 (868-915 MHz) or
SX1278 (433/470-510 MHz) LoRa radio, a 0.96in OLED, a CP2102 USB-to-UART bridge and a battery charger.
This record cites the V1 schematics, the V1 pinout diagram and the hardware update log Heltec hosts. Not the
V2 (8 MB flash, 40 MHz crystal), the V2.1, the ESP32-S3 V3 or the V4.
