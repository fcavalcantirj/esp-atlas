---
id: m5stick-cplus2__nerdminer-modded
type: recipe
board: m5stick-cplus2
firmware: nerdminer-modded
status: unverified
chip_family: esp32
notes: "nerdminer-modded names this board as m5stick-c-plus2 in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stick-cplus2."
sources:
- field: '*'
  url: https://github.com/HenrysCat/NerdMiner-Modded
  verified: '2026-12-16'
- field: board
  url: https://github.com/henryscat/nerdminer-modded/blob/main/platformio.ini#L49
  verified: '2026-12-16'
---

# m5stick-cplus2 x nerdminer-modded

`nerdminer-modded` declares `m5stick-c-plus2` in its platformio.ini; that name resolves to the catalogued board `m5stick-cplus2` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `m5stick-c-plus2` — https://github.com/henryscat/nerdminer-modded/blob/main/platformio.ini#L49
