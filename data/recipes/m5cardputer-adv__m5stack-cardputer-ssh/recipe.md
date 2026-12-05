---
id: m5cardputer-adv__m5stack-cardputer-ssh
type: recipe
board: m5cardputer-adv
firmware: m5stack-cardputer-ssh
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the repository description names the Cardputer ADV as its target: 'A portable generic SSH client for M5Stack Cardputer ADV'. Not tested on hardware for this atlas."
flash:
  method: release-bin
  bin_url: https://github.com/MangoX0567/M5Stack-Cardputer-SSH/releases/download/v1.0.0/M5Stack-Cardputer-SSH-full.bin
  offset: '0x0'
tested:
  status: 'broken'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v1.0.0'
  asset_url: 'https://github.com/MangoX0567/M5Stack-Cardputer-SSH/releases/download/v1.0.0/M5Stack-Cardputer-SSH-full.bin'
  sha256: '6c4678ba3303d7e68ca503bb1aa31d06154b0539c76c6953e84492fbcad39c98'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/c833faf5ef60d5d2f5a16daa3848b893d5318288/docs/lab/m5cardputer-adv/m5cardputer-adv__m5stack-cardputer-ssh/20261203T134243Z.log'
  capture_seconds: 30
  resets: 24
sources:
- field: '*'
  url: https://github.com/MangoX0567/M5Stack-Cardputer-SSH
  verified: '2026-11-15'
- field: board
  url: https://github.com/MangoX0567/M5Stack-Cardputer-SSH
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/MangoX0567/M5Stack-Cardputer-SSH/releases/download/v1.0.0/M5Stack-Cardputer-SSH-full.bin
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/c833faf5ef60d5d2f5a16daa3848b893d5318288/docs/lab/m5cardputer-adv/m5cardputer-adv__m5stack-cardputer-ssh/20261203T134243Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/MangoX0567/M5Stack-Cardputer-SSH/releases/download/v1.0.0/M5Stack-Cardputer-SSH-full.bin
  verified: '2026-12-03'
---

m5stack-cardputer-ssh on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own repository description targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
