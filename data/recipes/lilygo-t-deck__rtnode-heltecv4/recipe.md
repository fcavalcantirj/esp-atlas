---
id: lilygo-t-deck__rtnode-heltecv4
type: recipe
board: lilygo-t-deck
firmware: rtnode-heltecv4
status: unverified
chip_family: esp32-s3
flash:
  env: "lilygo-t-deck"
notes: "rtnode-heltecv4 names this board as esp32-s3-devkitc-1 in its platformio.ini (env lilygo-t-deck); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-deck."
sources:
- field: '*'
  url: https://github.com/jrl290/RTNode-HeltecV4
  verified: '2026-12-14'
- field: flash.env
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L168
  verified: '2026-12-14'
- field: board
  url: https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L168
  verified: '2026-12-14'
---

# lilygo-t-deck x rtnode-heltecv4

`rtnode-heltecv4` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-deck` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/jrl290/RTNode-HeltecV4/blob/main/platformio.ini#L168
