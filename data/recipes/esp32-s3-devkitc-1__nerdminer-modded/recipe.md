---
id: esp32-s3-devkitc-1__nerdminer-modded
type: recipe
board: esp32-s3-devkitc-1
firmware: nerdminer-modded
status: unverified
chip_family: esp32-s3
flash:
  env: "ESP32-S3-devKitv1"
notes: "nerdminer-modded names this board as esp32-s3-devkitc-1 in its platformio.ini (env ESP32-S3-devKitv1); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names esp32-s3-devkitc-1."
sources:
- field: '*'
  url: https://github.com/HenrysCat/NerdMiner-Modded
  verified: '2026-12-16'
- field: flash.env
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L598
  verified: '2026-12-16'
- field: board
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L598
  verified: '2026-12-16'
---

# esp32-s3-devkitc-1 x nerdminer-modded

`nerdminer-modded` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `esp32-s3-devkitc-1` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L598
