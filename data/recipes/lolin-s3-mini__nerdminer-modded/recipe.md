---
id: lolin-s3-mini__nerdminer-modded
type: recipe
board: lolin-s3-mini
firmware: nerdminer-modded
status: unverified
chip_family: esp32-s3
flash:
  env: "ESP32-S3-mini-wemos"
notes: "nerdminer-modded names this board as lolin_s3_mini in its platformio.ini (env ESP32-S3-mini-wemos); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lolin-s3-mini."
sources:
- field: '*'
  url: https://github.com/HenrysCat/NerdMiner-Modded
  verified: '2026-12-16'
- field: flash.env
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L270
  verified: '2026-12-16'
- field: board
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L270
  verified: '2026-12-16'
- field: board
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L370
  verified: '2026-12-16'
---

# lolin-s3-mini x nerdminer-modded

`nerdminer-modded` declares `lolin_s3_mini` in its platformio.ini; that name resolves to the catalogued board `lolin-s3-mini` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `lolin_s3_mini` — https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L270
- rank 2 platformio: `lolin_s3_mini` — https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L370
