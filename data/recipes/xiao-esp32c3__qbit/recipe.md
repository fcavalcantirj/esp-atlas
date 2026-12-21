---
id: xiao-esp32c3__qbit
type: recipe
board: xiao-esp32c3
firmware: qbit
status: unverified
chip_family: esp32-c3
notes: "qbit names this board as seeed_xiao_esp32c3 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names xiao-esp32c3."
sources:
- field: '*'
  url: https://github.com/SeanChangX/QBIT
  verified: '2026-12-19'
- field: board
  url: https://github.com/seanchangx/qbit/blob/main/firmware/platformio.ini#L15
  verified: '2026-12-19'
---

# xiao-esp32c3 x qbit

`qbit` declares `seeed_xiao_esp32c3` in its platformio.ini; that name resolves to the catalogued board `xiao-esp32c3` (esp32-c3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `seeed_xiao_esp32c3` — https://github.com/seanchangx/qbit/blob/main/firmware/platformio.ini#L15
