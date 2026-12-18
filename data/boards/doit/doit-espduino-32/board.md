---
id: doit-espduino-32
type: board
brand: doit
name: DOIT ESPDUINO-32
aka:
- ESPDuino-32
- DOIT ESPduino32
- esp32doit-espduino
soc: esp32
dimensions_mm:
- 53
- 66
- 13.5
usb:
  bridge: ch340
usb_serial: ch340
download_mode:
  mode: auto
notes:
- DOIT's wiki describes it as "ESPDuino-32 board is from ESP32 module, which is compatible
  with Arduino"; the DOIT manual (V1.0, 2017-05-25) says "ESPDUINO-32 开发板基于我司 ESP-32
  WiFi 模块研发" and that it fits all Arduino shields ("兼容 Aduino 所有拓展板")
- The on-board module is DOIT's own ESP-32 module, which the manual does not tie to
  an Espressif module part, so the module id is omitted and the board points at the
  soc
- 'Dimensions from the manual''s size table (表 7.1): 66 mm long, 53 mm wide, 13.5
  mm high, 1X42 pins at 2.54 mm pitch'
- 'Power per the manual: 5.0 V to 12 V DC (5 V on the USB port, 5 V to 12 V on the
  DC jack); the schematic shows the DC input through an MP1482 buck to 5 V and an
  NCP1117 regulator to 3.3 V'
- 'LEDs per the manual: LED1 on 3.3 V lights at power-up; LED2 is on IO2 and lights
  when IO2 is high. EN is wired to the ESP32 EN pin; module IO output current is at
  most 12 mA'
- Download mode is automatic per the manual (an auto-detect circuit, no button needed);
  the schematic shows the CH340C DTR/RTS driving EN and IO0 through two S8050 transistors
- The USB bridge (CH340C) is read from the schematic DOIT's wiki page links for this
  board (ESPduino-32s.pdf); the USB connector type is not stated in text by any cited
  page (omitted)
- Flash size is not stated by any DOIT page (omitted); the pioarduino definition esp32doit-espduino
  only configures builds for a 4MB flash
- Distinct from DOIT's ESP8266-based ESPDuino and from the DOIT ESP32 DEVKIT V1 (esp32-doit-devkit-v1)
platformio_definitions:
- id: esp32doit-espduino
  platform_package: platformio/espressif32@8.0.0
  manifest_digest: f700bc1fe23abe38c0cd2cf34ad0d948d43b7af9620932e7b3e8c67b6a713308
- id: esp32doit-espduino
  platform_package: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
  manifest_digest: 70ccb938c06c37ac5f673a73f51741fc113990d0ff593ee31f96d8c7fc70fda4
sources:
- field: '*'
  url: https://github.com/SmartArduino/ESPboard/blob/master/ESPDUINO-32%E4%BA%A7%E5%93%81%E4%BD%BF%E7%94%A8%E6%89%8B%E5%86%8C.pdf
  verified: '2026-12-16'
- field: '*'
  url: https://github.com/SmartArduino/SZDOITWiKi/wiki/ESP8266%2D%2D%2DESPduino-32
  verified: '2026-12-16'
- field: name
  url: https://github.com/SmartArduino/ESPboard/blob/master/ESPDUINO-32%E4%BA%A7%E5%93%81%E4%BD%BF%E7%94%A8%E6%89%8B%E5%86%8C.pdf
  verified: '2026-12-16'
- field: aka
  url: https://github.com/SmartArduino/SZDOITWiKi/wiki/ESP8266%2D%2D%2DESPduino-32
  verified: '2026-12-16'
- field: aka
  url: https://github.com/pioarduino/platform-espressif32/blob/32f6bf400b276b0f61cf42c50490a7808ee3457e/boards/esp32doit-espduino.json
  verified: '2026-12-16'
- field: soc
  url: https://github.com/SmartArduino/ESPboard/blob/master/ESPDUINO-32%E4%BA%A7%E5%93%81%E4%BD%BF%E7%94%A8%E6%89%8B%E5%86%8C.pdf
  verified: '2026-12-16'
- field: dimensions_mm
  url: https://github.com/SmartArduino/ESPboard/blob/master/ESPDUINO-32%E4%BA%A7%E5%93%81%E4%BD%BF%E7%94%A8%E6%89%8B%E5%86%8C.pdf
  verified: '2026-12-16'
- field: usb.bridge
  url: https://github.com/SmartArduino/ESPboard/blob/master/ESPduino-32s.pdf
  verified: '2026-12-16'
- field: usb_serial
  url: https://github.com/SmartArduino/ESPboard/blob/master/ESPduino-32s.pdf
  verified: '2026-12-16'
- field: download_mode
  url: https://github.com/SmartArduino/ESPboard/blob/master/ESPDUINO-32%E4%BA%A7%E5%93%81%E4%BD%BF%E7%94%A8%E6%89%8B%E5%86%8C.pdf
  verified: '2026-12-16'
- field: platformio_definitions
  url: https://github.com/platformio/platform-espressif32/blob/v8.0.0/boards/esp32doit-espduino.json
  verified: '2026-12-18'
- field: platformio_definitions
  url: https://github.com/pioarduino/platform-espressif32/blob/61.04.00/boards/esp32doit-espduino.json
  verified: '2026-12-18'
---

# DOIT ESPDUINO-32

An ESP32 board from DOIT (Shenzhen Doctors of Intelligence & Technology) built on DOIT's own ESP-32 module and made to take Arduino shields. It measures 66 × 53 × 13.5 mm, runs from 5 V USB or a 5-12 V DC jack, and flashes through a CH340C USB-UART bridge with automatic download mode.
