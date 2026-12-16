---
id: m5stick-cplus__nerdminer-modded
type: recipe
board: m5stick-cplus
firmware: nerdminer-modded
status: unverified
chip_family: esp32
flash:
  env: "M5Stick-CPlus"
notes: "nerdminer-modded names this board as m5stick-c in its platformio.ini (env M5Stick-CPlus); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stick-cplus."
sources:
- field: '*'
  url: https://github.com/HenrysCat/NerdMiner-Modded
  verified: '2026-12-16'
- field: flash.env
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L162
  verified: '2026-12-16'
- field: board
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L162
  verified: '2026-12-16'
---

# m5stick-cplus x nerdminer-modded

`nerdminer-modded` declares `m5stick-c` in its platformio.ini; that name resolves to the catalogued board `m5stick-cplus` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stick-c` — https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L162
