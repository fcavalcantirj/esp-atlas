---
id: m5stack-cores3__bgeigiezen
type: recipe
board: m5stack-cores3
firmware: bgeigiezen
status: unverified
chip_family: esp32-s3
flash:
  env: "m5stack-cores3-unified"
notes: "bgeigiezen names this board as m5stack-cores3 in its platformio.ini (env m5stack-cores3-unified); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stack-cores3."
sources:
- field: '*'
  url: https://github.com/Safecast/bGeigieZen
  verified: '2026-12-15'
- field: flash.env
  url: https://github.com/Safecast/bGeigieZen/blob/development/platformio.ini#L48
  verified: '2026-12-15'
- field: board
  url: https://github.com/Safecast/bGeigieZen/blob/development/platformio.ini#L48
  verified: '2026-12-15'
---

# m5stack-cores3 x bgeigiezen

`bgeigiezen` declares `m5stack-cores3` in its platformio.ini; that name resolves to the catalogued board `m5stack-cores3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stack-cores3` — https://github.com/Safecast/bGeigieZen/blob/development/platformio.ini#L48
