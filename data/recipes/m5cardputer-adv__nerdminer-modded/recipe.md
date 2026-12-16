---
id: m5cardputer-adv__nerdminer-modded
type: recipe
board: m5cardputer-adv
firmware: nerdminer-modded
status: unverified
chip_family: esp32-s3
flash:
  env: "M5-Cardputer-Adv"
notes: "nerdminer-modded names this board as esp32-s3-devkitc-1 in its platformio.ini (env M5-Cardputer-Adv); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer-adv."
sources:
- field: '*'
  url: https://github.com/HenrysCat/NerdMiner-Modded
  verified: '2026-12-16'
- field: flash.env
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L1496
  verified: '2026-12-16'
- field: board
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L1496
  verified: '2026-12-16'
---

# m5cardputer-adv x nerdminer-modded

`nerdminer-modded` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L1496
