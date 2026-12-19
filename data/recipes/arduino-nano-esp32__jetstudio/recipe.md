---
id: arduino-nano-esp32__jetstudio
type: recipe
board: arduino-nano-esp32
firmware: jetstudio
status: unverified
chip_family: esp32-s3
notes: "jetstudio names this board as arduino_nano_esp32 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names arduino-nano-esp32."
sources:
- field: '*'
  url: https://github.com/fedyfausto/JetStudio
  verified: '2026-12-19'
- field: board
  url: https://github.com/fedyfausto/jetstudio/blob/main/firmware/boards.ini#L66
  verified: '2026-12-19'
---

# arduino-nano-esp32 x jetstudio

`jetstudio` declares `arduino_nano_esp32` in its platformio.ini; that name resolves to the catalogued board `arduino-nano-esp32` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `arduino_nano_esp32` — https://github.com/fedyfausto/jetstudio/blob/main/firmware/boards.ini#L66
