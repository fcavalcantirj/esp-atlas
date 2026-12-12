---
id: m5stack-core2__strumento
type: recipe
board: m5stack-core2
firmware: strumento
status: unverified
chip_family: esp32
notes: "strumento names this board as m5stack-core2 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stack-core2."
sources:
- field: '*'
  url: https://github.com/felixrieseberg/strumento
  verified: '2026-12-12'
- field: board
  url: https://github.com/felixrieseberg/strumento/blob/main/platformio.ini#L4
  verified: '2026-12-12'
---

# m5stack-core2 x strumento

`strumento` declares `m5stack-core2` in its platformio.ini; that name resolves to the catalogued board `m5stack-core2` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `m5stack-core2` — https://github.com/felixrieseberg/strumento/blob/main/platformio.ini#L4
