---
id: m5cardputer-adv__m5-crystal
type: recipe
board: m5cardputer-adv
firmware: m5-crystal
status: unverified
chip_family: esp32-s3
flash:
  env: "cardputer-adv"
notes: "m5-crystal names this board as esp32-s3-devkitc-1 in its platformio.ini (env cardputer-adv); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer-adv."
tested:
  status: 'broken'
  via: 'lab'
  as_of: '2026-12-30'
  version: 'v1.4.2'
  asset_url: 'https://github.com/Dlazder/m5_crystal_firmware/releases/download/v1.4.2/crystal_firmware_cardputer-adv_v1.4.2.bin'
  sha256: 'b435fa98d72d255d6a491df61c05d797bcd3347f3fb8820ecf8e6f8e87cb61ae'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/98cfba96e57ef2f213667aace61eabadcdb13171/docs/lab/m5cardputer-adv/m5cardputer-adv__m5-crystal/20261230T053249Z.log'
  capture_seconds: 30
  resets: 22
sources:
- field: '*'
  url: https://github.com/Dlazder/m5_crystal_firmware
  verified: '2026-12-21'
- field: flash.env
  url: https://github.com/Dlazder/m5_crystal_firmware/blob/main/platformio.ini#L59
  verified: '2026-12-21'
- field: board
  url: https://github.com/Dlazder/m5_crystal_firmware/blob/main/platformio.ini#L59
  verified: '2026-12-21'
- field: board
  url: https://github.com/Dlazder/m5_crystal_firmware/blob/main/.github/workflows/build_pio.yml
  verified: '2026-12-21'
- field: tested.asset_url
  url: https://github.com/Dlazder/m5_crystal_firmware/releases/download/v.1.4.1/crystal_firmware_cardputer-adv_v1.4.1.bin
  verified: '2026-12-23'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/f49f7b021c30050726b10e9c6710ada9dabb8543/docs/lab/m5cardputer-adv/m5cardputer-adv__m5-crystal/20261223T052213Z.log
  verified: '2026-12-23'
- field: tested.asset_url
  url: https://github.com/Dlazder/m5_crystal_firmware/releases/download/v1.4.2/crystal_firmware_cardputer-adv_v1.4.2.bin
  verified: '2026-12-30'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/98cfba96e57ef2f213667aace61eabadcdb13171/docs/lab/m5cardputer-adv/m5cardputer-adv__m5-crystal/20261230T053249Z.log
  verified: '2026-12-30'
---

# m5cardputer-adv x m5-crystal

`m5-crystal` declares `esp32-s3-devkitc-1` in its platformio.ini; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `esp32-s3-devkitc-1` — https://github.com/Dlazder/m5_crystal_firmware/blob/main/platformio.ini#L59
- rank 3 ci: `cardputer-adv` — https://github.com/Dlazder/m5_crystal_firmware/blob/main/.github/workflows/build_pio.yml
