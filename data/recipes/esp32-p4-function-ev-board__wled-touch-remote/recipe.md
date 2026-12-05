---
id: esp32-p4-function-ev-board__wled-touch-remote
type: recipe
board: esp32-p4-function-ev-board
firmware: wled-touch-remote
status: unverified
chip_family: esp32-p4
notes: "wled-touch-remote names this board as esp32-p4-evboard in its release; derived from the repo's own build files, not verified on hardware."
sources:
- field: '*'
  url: https://github.com/figamore/wled-touch-remote
  verified: '2026-12-05'
- field: board
  url: https://github.com/figamore/wled-touch-remote/blob/main/platformio.ini#L88
  verified: '2026-12-05'
---

# esp32-p4-function-ev-board x wled-touch-remote

`wled-touch-remote` declares `esp32-p4-evboard` in its release; that name resolves to the catalogued board `esp32-p4-function-ev-board` (esp32-p4). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `esp32-p4-evboard` — https://github.com/figamore/wled-touch-remote/blob/main/platformio.ini#L88
