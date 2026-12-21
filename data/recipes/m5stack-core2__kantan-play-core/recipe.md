---
id: m5stack-core2__kantan-play-core
type: recipe
board: m5stack-core2
firmware: kantan-play-core
status: unverified
chip_family: esp32
flash:
  env: "esp32_arduino"
notes: "kantan-play-core names this board as m5stack-core2 in its platformio.ini (env esp32_arduino); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stack-core2."
sources:
- field: '*'
  url: https://github.com/InstaChord/KANTAN_Play_core
  verified: '2026-12-18'
- field: flash.env
  url: https://github.com/InstaChord/KANTAN_Play_core/blob/main/platformio.ini#L98
  verified: '2026-12-18'
- field: board
  url: https://github.com/InstaChord/KANTAN_Play_core/blob/main/platformio.ini#L98
  verified: '2026-12-18'
---

# m5stack-core2 x kantan-play-core

`kantan-play-core` declares `m5stack-core2` in its platformio.ini; that name resolves to the catalogued board `m5stack-core2` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stack-core2` — https://github.com/InstaChord/KANTAN_Play_core/blob/main/platformio.ini#L98
- rank 2 platformio: `m5stack-core2` — https://github.com/InstaChord/KANTAN_Play_core/blob/main/platformio.ini#L98
- rank 2 platformio: `m5stack-core2` — https://github.com/InstaChord/KANTAN_Play_core/blob/main/platformio.ini#L98
