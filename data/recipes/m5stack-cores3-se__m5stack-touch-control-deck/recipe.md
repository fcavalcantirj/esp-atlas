---
id: m5stack-cores3-se__m5stack-touch-control-deck
type: recipe
board: m5stack-cores3-se
firmware: m5stack-touch-control-deck
status: unverified
chip_family: esp32-s3
flash:
  env: "cores3_se"
notes: "m5stack-touch-control-deck names this board as m5stack-cores3 in its platformio.ini (env cores3_se); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stack-cores3-se."
sources:
- field: '*'
  url: https://github.com/lepczynski-cloud/M5Stack-Touch-Control-Deck
  verified: '2026-12-12'
- field: flash.env
  url: https://github.com/lepczynski-cloud/M5Stack-Touch-Control-Deck/blob/main/platformio.ini#L6
  verified: '2026-12-12'
- field: board
  url: https://github.com/lepczynski-cloud/M5Stack-Touch-Control-Deck/blob/main/platformio.ini#L6
  verified: '2026-12-12'
---

# m5stack-cores3-se x m5stack-touch-control-deck

`m5stack-touch-control-deck` declares `m5stack-cores3` in its platformio.ini; that name resolves to the catalogued board `m5stack-cores3-se` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stack-cores3` — https://github.com/lepczynski-cloud/M5Stack-Touch-Control-Deck/blob/main/platformio.ini#L6
