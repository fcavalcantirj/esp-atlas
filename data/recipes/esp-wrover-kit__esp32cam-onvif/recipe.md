---
id: esp-wrover-kit__esp32cam-onvif
type: recipe
board: esp-wrover-kit
firmware: esp32cam-onvif
status: unverified
chip_family: esp32
notes: "esp32cam-onvif names this board as esp-wrover-kit in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp-wrover-kit."
sources:
- field: '*'
  url: https://github.com/John-Varghese-EH/ESP32CAM-ONVIF
  verified: '2026-12-16'
- field: board
  url: https://github.com/john-varghese-eh/esp32cam-onvif/blob/main/platformio.ini#L41
  verified: '2026-12-16'
---

# esp-wrover-kit x esp32cam-onvif

`esp32cam-onvif` declares `esp-wrover-kit` in its platformio.ini; that name resolves to the catalogued board `esp-wrover-kit` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `esp-wrover-kit` — https://github.com/john-varghese-eh/esp32cam-onvif/blob/main/platformio.ini#L41
