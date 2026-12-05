---
id: m5cardputer-adv__meshcore-cardputer-adv
type: recipe
board: m5cardputer-adv
firmware: meshcore-cardputer-adv
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the repository description names the Cardputer ADV as its target: 'meshcore client for cardputer adv'. Not tested on hardware for this atlas."
flash:
  method: release-bin
  bin_url: https://github.com/sosprz/meshcore-cardputer-adv/releases/download/v1.15.81/M5Stack_Cardputer_ADV_companion_radio_ble-v1.15.81-35d04b56-merged.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v1.15.81'
  asset_url: 'https://github.com/sosprz/meshcore-cardputer-adv/releases/download/v1.15.81/M5Stack_Cardputer_ADV_companion_radio_ble-v1.15.81-35d04b56-merged.bin'
  sha256: '74f4434d225fdc2831f39bbc29f6ff04448cde2eab62f94b5535af66ceee3741'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/6a7ed271d5f733e4c2066a30b153a3d44382b3e9/docs/lab/m5cardputer-adv/m5cardputer-adv__meshcore-cardputer-adv/20261203T134038Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/sosprz/meshcore-cardputer-adv
  verified: '2026-11-15'
- field: board
  url: https://github.com/sosprz/meshcore-cardputer-adv
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/sosprz/meshcore-cardputer-adv/releases/download/v1.15.81/M5Stack_Cardputer_ADV_companion_radio_ble-v1.15.81-35d04b56-merged.bin
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/6a7ed271d5f733e4c2066a30b153a3d44382b3e9/docs/lab/m5cardputer-adv/m5cardputer-adv__meshcore-cardputer-adv/20261203T134038Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/sosprz/meshcore-cardputer-adv/releases/download/v1.15.81/M5Stack_Cardputer_ADV_companion_radio_ble-v1.15.81-35d04b56-merged.bin
  verified: '2026-12-03'
---

meshcore-cardputer-adv on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own repository description targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
