---
id: m5cardputer-adv__nerdminer-modded
type: recipe
board: m5cardputer-adv
firmware: nerdminer-modded
status: unverified
chip_family: esp32-s3
flash:
  env: "M5-Cardputer-Adv"
  bin_url: https://github.com/HenrysCat/NerdMiner-Modded/releases/download/v1.6.2/M5-Cardputer-Adv_factory.bin
  offset: '0x0'
notes: "nerdminer-modded names this board as esp32-s3-devkitc-1 in its platformio.ini (env M5-Cardputer-Adv); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer-adv."
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-17'
  version: 'v1.6.2'
  asset_url: 'https://github.com/HenrysCat/NerdMiner-Modded/releases/download/v1.6.2/M5-Cardputer-Adv_factory.bin'
  sha256: '1189ff82002389f34ac41e7509645a530b526edb1127e00ddc5e3a8b073dc42e'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/a9b5932b345a3f2b0b9f5e5602ccdb1e3e676f6c/docs/lab/m5cardputer-adv/m5cardputer-adv__nerdminer-modded/20261217T053758Z.log'
  capture_seconds: 30
  resets: 1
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
- field: tested.asset_url
  url: https://github.com/HenrysCat/NerdMiner-Modded/releases/download/v1.6.2/M5-Cardputer-Adv_factory.bin
  verified: '2026-12-17'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/a9b5932b345a3f2b0b9f5e5602ccdb1e3e676f6c/docs/lab/m5cardputer-adv/m5cardputer-adv__nerdminer-modded/20261217T053758Z.log
  verified: '2026-12-17'
- field: flash.bin_url
  url: https://github.com/HenrysCat/NerdMiner-Modded/releases/download/v1.6.2/M5-Cardputer-Adv_factory.bin
  verified: '2026-12-17'
---

# m5cardputer-adv x nerdminer-modded

`nerdminer-modded` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/HenrysCat/NerdMiner-Modded/blob/main/platformio.ini#L1496
