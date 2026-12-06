---
id: m5stack-cores3__kantan-play-core
type: recipe
board: m5stack-cores3
firmware: kantan-play-core
status: unverified
chip_family: esp32-s3
notes: "kantan-play-core names this board as m5stack-cores3 in its release; derived from the repo's own build files, not verified on hardware."
sources:
- field: '*'
  url: https://github.com/InstaChord/KANTAN_Play_core
  verified: '2026-12-05'
- field: board
  url: https://github.com/instachord/kantan_play_core/blob/main/platformio.ini#L151
  verified: '2026-12-05'
---

# m5stack-cores3 x kantan-play-core

`kantan-play-core` declares `m5stack-cores3` in its release; that name resolves to the catalogued board `m5stack-cores3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `m5stack-cores3` — https://github.com/instachord/kantan_play_core/blob/main/platformio.ini#L151
