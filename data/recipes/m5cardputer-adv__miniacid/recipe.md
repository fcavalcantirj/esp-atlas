---
id: m5cardputer-adv__miniacid
type: recipe
board: m5cardputer-adv
firmware: miniacid
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the repository description names the Cardputer ADV as its target: 'An Acid style mini groovebox for the M5Stack Cardputer ADV'. Not tested on hardware for this atlas."
flash:
  method: release-bin
  bin_url: https://github.com/urtubia/miniacid/releases/download/v0.0.9/miniacid_esp32fw-0_0_9.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-31'
  version: 'v0.0.9'
  asset_url: 'https://github.com/urtubia/miniacid/releases/download/v0.0.9/miniacid_esp32fw-0_0_9.bin'
  sha256: 'f0932574cc967aa00af8d3d403aa10f417002e7dbc572e63afd619045128dd00'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/e3e2d2bdfefc0278f7cf0bcb68b98f360423369e/docs/lab/m5cardputer-adv/m5cardputer-adv__miniacid/20261231T053006Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/urtubia/miniacid
  verified: '2026-11-15'
- field: board
  url: https://github.com/urtubia/miniacid
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/urtubia/miniacid/releases/download/v0.0.9/miniacid_esp32fw-0_0_9.bin
  verified: '2026-12-31'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/e3e2d2bdfefc0278f7cf0bcb68b98f360423369e/docs/lab/m5cardputer-adv/m5cardputer-adv__miniacid/20261231T053006Z.log
  verified: '2026-12-31'
- field: flash.bin_url
  url: https://github.com/urtubia/miniacid/releases/download/v0.0.9/miniacid_esp32fw-0_0_9.bin
  verified: '2026-12-31'
---

miniacid on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own repository description targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
