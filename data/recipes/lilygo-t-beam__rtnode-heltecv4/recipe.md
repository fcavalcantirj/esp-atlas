---
id: lilygo-t-beam__rtnode-heltecv4
type: recipe
board: lilygo-t-beam
firmware: rtnode-heltecv4
status: unverified
chip_family: esp32
notes: "rtnode-heltecv4 names this board as ttgo-t-beam in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-beam."
sources:
- field: '*'
  url: https://github.com/jrl290/RTNode-HeltecV4
  verified: '2026-12-14'
- field: board
  url: https://github.com/jrl290/rtnode-heltecv4/blob/main/platformio.ini#L83
  verified: '2026-12-14'
---

# lilygo-t-beam x rtnode-heltecv4

`rtnode-heltecv4` declares `ttgo-t-beam` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-beam` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `ttgo-t-beam` — https://github.com/jrl290/rtnode-heltecv4/blob/main/platformio.ini#L83
