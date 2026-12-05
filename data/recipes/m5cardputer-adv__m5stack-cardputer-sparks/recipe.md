---
id: m5cardputer-adv__m5stack-cardputer-sparks
type: recipe
board: m5cardputer-adv
firmware: m5stack-cardputer-sparks
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the repository description names the Cardputer ADV as its target: 'custom firmware for M5Stack‑Cardputer‑ADV'. Not tested on hardware for this atlas."
flash:
  method: release-bin
  bin_url: https://github.com/KyleBing/m5stack-cardputer-sparks/releases/download/v1.14/sparks-v1.14-merged.bin
  offset: '0x0'
tested:
  status: 'broken'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v1.14'
  asset_url: 'https://github.com/KyleBing/m5stack-cardputer-sparks/releases/download/v1.14/sparks-v1.14-merged.bin'
  sha256: 'ee7d96ccb4276563954a4e68ab737388ca323db0177ecf9aab0b4b2e038d7486'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/aca37881f5a074d62dff37275e0e32eac1c29240/docs/lab/m5cardputer-adv/m5cardputer-adv__m5stack-cardputer-sparks/20261203T135023Z.log'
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
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/aca37881f5a074d62dff37275e0e32eac1c29240/docs/lab/m5cardputer-adv/m5cardputer-adv__m5stack-cardputer-sparks/20261203T135023Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/KyleBing/m5stack-cardputer-sparks/releases/download/v1.14/sparks-v1.14-merged.bin
  verified: '2026-12-03'
---

m5stack-cardputer-sparks on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own repository description targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
