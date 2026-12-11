---
id: m5cardputer-adv__cypher-puter-os
type: recipe
board: m5cardputer-adv
firmware: cypher-puter-os
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the README names the Cardputer ADV as its target: 'Small, scriptable, and intentionally scoped to Cardputer ADV'. Not tested on hardware for this atlas."
flash:
  method: release-bin
  bin_url: https://github.com/dkyazzentwatwa/cypher-puter-os/releases/download/v0.1.3/cypher-os-launcher.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v0.1.3'
  asset_url: 'https://github.com/dkyazzentwatwa/cypher-puter-os/releases/download/v0.1.3/cypher-os-launcher.bin'
  sha256: '12b20a5a5a2e39a3a1eb1c41f03228406930c9e358c3cd3f78ebf497d9168a4f'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/a37aba3fed372541050c332c6aa29d05cd15ed6d/docs/lab/m5cardputer-adv/m5cardputer-adv__cypher-puter-os/20261203T140032Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/dkyazzentwatwa/cypher-puter-os
  verified: '2026-11-15'
- field: board
  url: https://github.com/dkyazzentwatwa/cypher-puter-os/blob/2b16064409b18485ef4163d77f5bf4375982b5a3/README.md
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/dkyazzentwatwa/cypher-puter-os/releases/download/v0.1.3/cypher-os-launcher.bin
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/a37aba3fed372541050c332c6aa29d05cd15ed6d/docs/lab/m5cardputer-adv/m5cardputer-adv__cypher-puter-os/20261203T140032Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/dkyazzentwatwa/cypher-puter-os/releases/download/v0.1.3/cypher-os-launcher.bin
  verified: '2026-12-03'
---

cypher-puter-os on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own README targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
