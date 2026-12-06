---
id: m5cardputer-adv__daoa-mini-cardputeradv
type: recipe
board: m5cardputer-adv
firmware: daoa-mini-cardputeradv
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the repository description names the Cardputer ADV as its target: 'Line-by-line Yi Jing casting on an M5Stack Cardputer ADV (ESP32-S3)'. Not tested on hardware for this atlas."
flash:
  method: release-bin
  bin_url: https://github.com/chatelp/daoa-mini-cardputeradv/releases/download/v1.0/daoa-mini-1.0-factory.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v1.0'
  asset_url: 'https://github.com/chatelp/daoa-mini-cardputeradv/releases/download/v1.0/daoa-mini-1.0-factory.bin'
  sha256: '9a752eb78ad0485a7c26eceaf4515a1a3b3010386bbc3f9ff833a8b104d73e54'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/ef74e2e0f50d459e72c903fa71f6550f7d19db5f/docs/lab/m5cardputer-adv/m5cardputer-adv__daoa-mini-cardputeradv/20261203T140455Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/chatelp/daoa-mini-cardputeradv
  verified: '2026-11-15'
- field: board
  url: https://github.com/chatelp/daoa-mini-cardputeradv
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/chatelp/daoa-mini-cardputeradv/releases/download/v1.0/daoa-mini-1.0-factory.bin
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/ef74e2e0f50d459e72c903fa71f6550f7d19db5f/docs/lab/m5cardputer-adv/m5cardputer-adv__daoa-mini-cardputeradv/20261203T140455Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/chatelp/daoa-mini-cardputeradv/releases/download/v1.0/daoa-mini-1.0-factory.bin
  verified: '2026-12-03'
---

daoa-mini-cardputeradv on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own repository description targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
