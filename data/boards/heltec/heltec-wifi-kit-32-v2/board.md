---
id: heltec-wifi-kit-32-v2
type: board
brand: heltec
name: WiFi Kit 32 (V2)
soc: esp32
form_factor: heltec
usb:
  bridge: cp2102
usb_serial: cp2102
display: OLED
notes:
- The second WiFi Kit 32. Heltec's V2 schematic (source file "WIFI_Kit_32(V2)", dated
  2019/9/25) shows a bare ESP32 with an external W25Q64 SPI flash, a CP2102 USB-to-UART
  bridge, a TP4054 and an "OLED Display" whose reset is wired to "16(OLED_RST)"
- Distinct from the WiFi Kit 32 V1 (W25Q32FVSS flash, MCP73831 charger), catalogued as
  heltec-wifi-kit-32; from the V2.1, whose own Heltec schematic is titled
  "WIFI_Kit_32(V2.1)"; and from the ESP32-S3 WiFi Kit 32 (V3), catalogued as heltec-wifi-kit-32-v3
- The "NEW WIFI Kit 32 Pinout Diagram" marks the pins used by the on-board OLED (GPIO4
  OLED_SDA, GPIO15 OLED_SCL, GPIO16 OLED_RST), warns "Pins with this arrow are used by
  on-board OLED", labels GPIO21 "Vext control" and states "GPIOs are 3.3V tolerant only"
- usb_serial derived from usb.bridge (cp2102)
sources:
- field: '*'
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V2.pdf
  verified: '2027-01-01'
- field: usb.bridge
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V2.pdf
  verified: '2027-01-01'
- field: usb_serial
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V2.pdf
  verified: '2027-01-01'
- field: display
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V2.pdf
  verified: '2027-01-01'
- field: notes
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V2.pdf
  verified: '2027-01-01'
- field: notes
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_pinoutDiagram_V2.pdf
  verified: '2027-01-01'
- field: notes
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V1.PDF
  verified: '2027-01-01'
- field: notes
  url: https://resource.heltec.cn/download/WiFi_Kit_32/WIFI_Kit_32_Schematic_diagram_V2.1.PDF
  verified: '2027-01-01'
---

# WiFi Kit 32 (V2)

Heltec's second WiFi Kit 32: a bare ESP32 with an external W25Q64 flash, an on-board OLED and a CP2102
USB-to-UART bridge. Heltec's product page now serves the V3, so this record cites only the V2 schematic and
pinout diagram Heltec still hosts. Not the V1 (W25Q32FVSS flash, MCP73831 charger), not the V2.1 and not the
ESP32-S3 V3.
