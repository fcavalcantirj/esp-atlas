---
id: m5cardputer-adv__cardbuddy
type: recipe
board: m5cardputer-adv
firmware: cardbuddy
status: unverified
chip_family: esp32-s3
notes: "cardbuddy names this board as Cardputer-Adv in its repository name/description; named in the repository itself, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer-adv."
flash:
  method: release-bin
  bin_url: https://github.com/konsumer/cardbuddy/releases/download/v0.1.4/cardbuddy.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v0.1.4'
  asset_url: 'https://github.com/konsumer/cardbuddy/releases/download/v0.1.4/cardbuddy.bin'
  sha256: '3b82ed7168549d34c8175740f691d5ffa10b655e037ceb1c6f95189e6c46921a'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/4932b0a5d6fcda64e5c87f793ba0f955fd16a769/docs/lab/m5cardputer-adv/m5cardputer-adv__cardbuddy/20261203T140248Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/konsumer/cardbuddy
  verified: '2026-11-20'
- field: board
  url: https://github.com/konsumer/cardbuddy
  verified: '2026-11-20'
- field: tested.asset_url
  url: https://github.com/konsumer/cardbuddy/releases/download/v0.1.4/cardbuddy.bin
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/4932b0a5d6fcda64e5c87f793ba0f955fd16a769/docs/lab/m5cardputer-adv/m5cardputer-adv__cardbuddy/20261203T140248Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/konsumer/cardbuddy/releases/download/v0.1.4/cardbuddy.bin
  verified: '2026-12-03'
---

# m5cardputer-adv x cardbuddy

`cardbuddy` declares `Cardputer-Adv` in its repository name/description; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 0 repo: `Cardputer-Adv` — https://github.com/konsumer/cardbuddy
