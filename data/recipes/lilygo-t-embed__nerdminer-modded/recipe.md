---
id: lilygo-t-embed__nerdminer-modded
type: recipe
board: lilygo-t-embed
firmware: nerdminer-modded
status: unverified
chip_family: esp32-s3
flash:
  env: "Lilygo-T-Embed"
notes: "nerdminer-modded names this board as esp32-s3-devkitc-1 in its platformio.ini (env Lilygo-T-Embed); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-embed."
sources:
- field: '*'
  url: https://github.com/HenrysCat/NerdMiner-Modded
  verified: '2026-12-16'
- field: flash.env
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L708
  verified: '2026-12-16'
- field: board
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L708
  verified: '2026-12-16'
---

# lilygo-t-embed x nerdminer-modded

`nerdminer-modded` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-embed` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L708
