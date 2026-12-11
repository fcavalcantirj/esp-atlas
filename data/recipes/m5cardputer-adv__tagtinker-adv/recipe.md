---
id: m5cardputer-adv__tagtinker-adv
type: recipe
board: m5cardputer-adv
firmware: tagtinker-adv
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the README names the Cardputer ADV as its target: 'TagTinker ADV turns the Cardputer ADV into a handheld infrared shelf-label editor.'. Not tested on hardware for this atlas."
flash:
  method: release-bin
  bin_url: https://github.com/i12bp8/tagtinker-adv/releases/download/v0.1.0/tagtinker-adv-v0.1.0-merged.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v0.1.0'
  asset_url: 'https://github.com/i12bp8/tagtinker-adv/releases/download/v0.1.0/tagtinker-adv-v0.1.0-merged.bin'
  sha256: '5f161f9f145808f369fc17355621c51fcc3d07173c239363bacfc1ba910cc9bf'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/5222925016db6e1ed5ed2430db0907bce36c4bad/docs/lab/m5cardputer-adv/m5cardputer-adv__tagtinker-adv/20261203T134602Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/i12bp8/tagtinker-adv
  verified: '2026-11-15'
- field: board
  url: https://github.com/i12bp8/tagtinker-adv/blob/fb8a0669bbdfe77c51bdbd5adbb8cb2ab00f2db2/README.md
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/i12bp8/tagtinker-adv/releases/download/v0.1.0/tagtinker-adv-v0.1.0-merged.bin
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/5222925016db6e1ed5ed2430db0907bce36c4bad/docs/lab/m5cardputer-adv/m5cardputer-adv__tagtinker-adv/20261203T134602Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/i12bp8/tagtinker-adv/releases/download/v0.1.0/tagtinker-adv-v0.1.0-merged.bin
  verified: '2026-12-03'
---

tagtinker-adv on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own README targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
