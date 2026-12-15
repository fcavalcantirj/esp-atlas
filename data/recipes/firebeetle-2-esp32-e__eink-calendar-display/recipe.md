---
id: firebeetle-2-esp32-e__eink-calendar-display
type: recipe
board: firebeetle-2-esp32-e
firmware: eink-calendar-display
status: unverified
chip_family: esp32
notes: "eink-calendar-display names this board as dfrobot_firebeetle2_esp32e in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names firebeetle-2-esp32-e."
sources:
- field: '*'
  url: https://github.com/chpeer/eink-calendar-display
  verified: '2026-12-15'
- field: board
  url: https://github.com/chpeer/eink-calendar-display/blob/main/platformio.ini#L13
  verified: '2026-12-15'
---

# firebeetle-2-esp32-e x eink-calendar-display

`eink-calendar-display` declares `dfrobot_firebeetle2_esp32e` in its platformio.ini; that name resolves to the catalogued board `firebeetle-2-esp32-e` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `dfrobot_firebeetle2_esp32e` — https://github.com/chpeer/eink-calendar-display/blob/main/platformio.ini#L13
