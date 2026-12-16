---
id: m5stamp-s3__nerdminer-modded
type: recipe
board: m5stamp-s3
firmware: nerdminer-modded
status: unverified
chip_family: esp32-s3
flash:
  env: "M5-StampS3"
notes: "nerdminer-modded names this board as m5stack-stamps3 in its platformio.ini (env M5-StampS3); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — carrier: module-only build env(s) M5-StampS3."
sources:
- field: '*'
  url: https://github.com/HenrysCat/NerdMiner-Modded
  verified: '2026-12-16'
- field: flash.env
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L1462
  verified: '2026-12-16'
- field: board
  url: https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L1462
  verified: '2026-12-16'
---

# m5stamp-s3 x nerdminer-modded

`nerdminer-modded` declares `m5stack-stamps3` in its platformio.ini; that name resolves to the catalogued board `m5stamp-s3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stack-stamps3` — https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L1462
