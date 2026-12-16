---
id: beetle-esp32-c3__ens160-aht21
type: recipe
board: beetle-esp32-c3
firmware: ens160-aht21
status: unverified
chip_family: esp32-c3
notes: "ens160-aht21 names this board as dfrobot_beetle_esp32c3 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names beetle-esp32-c3."
sources:
- field: '*'
  url: https://github.com/b0rxx/ens160-aht21
  verified: '2026-12-15'
- field: board
  url: https://github.com/b0rxx/ens160-aht21/blob/master/platformio.ini#L13
  verified: '2026-12-15'
---

# beetle-esp32-c3 x ens160-aht21

`ens160-aht21` declares `dfrobot_beetle_esp32c3` in its platformio.ini; that name resolves to the catalogued board `beetle-esp32-c3` (esp32-c3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `dfrobot_beetle_esp32c3` — https://github.com/b0rxx/ens160-aht21/blob/master/platformio.ini#L13
