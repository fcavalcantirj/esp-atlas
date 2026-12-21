---
id: lilygo-t-beam__esp32-template
type: recipe
board: lilygo-t-beam
firmware: esp32-template
status: unverified
chip_family: esp32
flash:
  env: "ttgo_t_beam_v0_7"
notes: "esp32-template names this board as ttgo-t-beam in its platformio.ini (env ttgo_t_beam_v0_7); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-beam."
sources:
- field: '*'
  url: https://github.com/mcuw/ESP32-template
  verified: '2026-12-21'
- field: flash.env
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L90
  verified: '2026-12-21'
- field: board
  url: https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L90
  verified: '2026-12-21'
---

# lilygo-t-beam x esp32-template

`esp32-template` declares `ttgo-t-beam` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-beam` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `ttgo-t-beam` — https://github.com/mcuw/ESP32-template/blob/main/platformio.ini#L90
