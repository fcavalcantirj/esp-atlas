---
id: m5cardputer-adv__m5stack-cardputer-sparks
type: recipe
board: m5cardputer-adv
firmware: m5stack-cardputer-sparks
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the repository description names the Cardputer ADV as its target: 'custom firmware for M5Stack‑Cardputer‑ADV'. Not tested on hardware for this atlas."
tested:
  status: 'broken'
  via: 'lab'
  as_of: '2026-12-30'
  version: 'v1.15'
  asset_url: 'https://github.com/KyleBing/m5stack-cardputer-sparks/releases/download/v1.15/sparks-v1.15-merged.bin'
  sha256: '04e33e76e23163fcdd0f6611f333b97bb5479fe468ec6e0dd1ea5db226b7bea8'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/72eb235db364fd2c24dd164390098e5383c9956d/docs/lab/m5cardputer-adv/m5cardputer-adv__m5stack-cardputer-sparks/20261230T053623Z.log'
  capture_seconds: 30
  resets: 24
sources:
- field: '*'
  url: https://github.com/KyleBing/m5stack-cardputer-sparks
  verified: '2026-11-15'
- field: board
  url: https://github.com/KyleBing/m5stack-cardputer-sparks
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/KyleBing/m5stack-cardputer-sparks/releases/download/v1.14/sparks-v1.14-merged.bin
  verified: '2026-12-10'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/c515ab0d02fc15fea79fecd5876749bad62bac61/docs/lab/m5cardputer-adv/m5cardputer-adv__m5stack-cardputer-sparks/20261210T235428Z.log
  verified: '2026-12-10'
- field: tested.asset_url
  url: https://github.com/KyleBing/m5stack-cardputer-sparks/releases/download/v1.15/sparks-v1.15-merged.bin
  verified: '2026-12-30'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/72eb235db364fd2c24dd164390098e5383c9956d/docs/lab/m5cardputer-adv/m5cardputer-adv__m5stack-cardputer-sparks/20261230T053623Z.log
  verified: '2026-12-30'
---

m5stack-cardputer-sparks on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own repository description targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
