---
id: m5cardputer-adv__unigeek
type: recipe
board: m5cardputer-adv
firmware: unigeek
status: unverified
chip_family: esp32-s3
flash:
  method: release-bin
  bin_url: https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin
  offset: '0x0'
tested:
  status: boots
  via: lab
  as_of: '2026-12-01'
  version: '1.9.0'
  asset_url: https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin
  sha256: '3333333333333333333333333333333333333333333333333333333333333333'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/20261201T000000Z.log
  capture_seconds: 30
  resets: 1
notes: "unigeek names this board as m5_cardputer_adv in its release."
sources:
- field: '*'
  url: https://github.com/lshaf/unigeek
  verified: '2026-11-20'
- field: tested.asset_url
  url: https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin
  verified: '2026-12-01'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/20261201T000000Z.log
  verified: '2026-12-01'
- field: flash.bin_url
  url: https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin
  verified: '2026-12-01'
---

unigeek on the M5Stack Cardputer-Adv.
