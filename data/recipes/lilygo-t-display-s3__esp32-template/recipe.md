---
id: lilygo-t-display-s3__esp32-template
type: recipe
board: lilygo-t-display-s3
firmware: esp32-template
status: unverified
chip_family: esp32-s3
flash:
  env: "lilygo_t_display_s3"
notes: "esp32-template names this board as lilygo-t-display-s3 in its platformio.ini (env lilygo_t_display_s3); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-display-s3."
sources:
- field: '*'
  url: https://github.com/mcuw/ESP32-template
  verified: '2026-12-21'
- field: flash.env
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L186
  verified: '2026-12-21'
- field: board
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L186
  verified: '2026-12-21'
---

# lilygo-t-display-s3 x esp32-template

`esp32-template` declares `lilygo-t-display-s3` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-display-s3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `lilygo-t-display-s3` — https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L186
