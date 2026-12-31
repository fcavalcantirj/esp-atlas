---
id: heltec-wifi-kit-32
type: board
brand: heltec
name: WiFi Kit 32 (V1)
soc: esp32
form_factor: heltec
usb:
  bridge: cp2102
usb_serial: cp2102
power:
  charging: true
display: 0.96in OLED
notes:
- The original WiFi Kit 32. Heltec's V1 schematic, titled "ESP32 & 0.96 Inch OLED
  display", shows a bare ESP32 with an external "W25Q32FVSS" SPI flash, a "CP2102"
  USB-to-UART bridge and an "MCP73831" lithium charger in its "Charging circuit"
- Distinct from the WiFi Kit 32 V2 (Heltec's V2 schematic shows a W25Q64 flash and
  a TP4054 charger) and from the ESP32-S3 WiFi Kit 32 (V3), catalogued as heltec-wifi-kit-32-v3
- The V1 pinout diagram marks the pins used by the on-board OLED (GPIO4 OLED_SDA,
  GPIO15 OLED_SCL, GPIO16 OLED_RST) and states "GPIOs are 3.3V tolerant only"
- usb_serial derived from usb.bridge (cp2102)
getting_started: https://docs.heltec.org/en/node/esp32/wifi_kit_32/index.html
sources:
- field: '*'
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V1.PDF
  verified: '2026-12-31'
- field: usb.bridge
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V1.PDF
  verified: '2026-12-31'
- field: usb_serial
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V1.PDF
  verified: '2026-12-31'
- field: power.charging
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V1.PDF
  verified: '2026-12-31'
- field: display
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V1.PDF
  verified: '2026-12-31'
- field: notes
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI%20Kit%2032_pinoutDiagram_V1.pdf
  verified: '2026-12-31'
- field: getting_started
  url: https://docs.heltec.org/en/node/esp32/wifi_kit_32/index.html
  verified: '2026-12-31'
---

# WiFi Kit 32 (V1)

Heltec's original WiFi Kit 32: a bare ESP32 on a board with a 0.96in OLED, a CP2102 USB-to-UART bridge and a
lithium battery charger. Heltec no longer publishes a product page for it (the old address now serves the V3);
this record cites only the V1 schematic and pinout diagram Heltec still hosts. Not the V2 (W25Q64 flash, TP4054
charger) and not the ESP32-S3 V3.
