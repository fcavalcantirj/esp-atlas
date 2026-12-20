---
id: lilygo-t-deck__meshcaching
type: recipe
board: lilygo-t-deck
firmware: meshcaching
status: unverified
chip_family: esp32-s3
flash:
  env: "tdeck"
notes: "meshcaching names this board as t-deck in its platformio.ini (env tdeck); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-deck."
sources:
- field: '*'
  url: https://github.com/tutoduino/meshcaching
  verified: '2026-12-20'
- field: flash.env
  url: https://github.com/tutoduino/meshcaching/blob/main/platformio.ini#L124
  verified: '2026-12-20'
- field: board
  url: https://github.com/tutoduino/meshcaching/blob/main/platformio.ini#L124
  verified: '2026-12-20'
---

# lilygo-t-deck x meshcaching

`meshcaching` declares `t-deck` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-deck` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `t-deck` — https://github.com/tutoduino/meshcaching/blob/main/platformio.ini#L124
