---
id: m5cardputer-adv__meshtastic-adv
type: recipe
board: m5cardputer-adv
firmware: meshtastic-adv
status: unverified
chip_family: esp32-s3
notes: "Board-specific evidence: the repository description names the Cardputer ADV as its target: 'Keyboard-first Meshtastic client for the M5Stack Cardputer ADV'. Not tested on hardware for this atlas."
flash:
  method: release-bin
  bin_url: https://github.com/anton-vinogradov/meshtastic-adv/releases/download/v1.1.2/meshtastic-adv-cardputer-adv-merged.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v1.1.2'
  asset_url: 'https://github.com/anton-vinogradov/meshtastic-adv/releases/download/v1.1.2/meshtastic-adv-cardputer-adv-merged.bin'
  sha256: '533ad6667c5171211bb2d8357ae5ced37e78f1b994ab6ccadcbc658ffe1821a1'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/2d11b3724f7b96972d8eb23a6e5e75ddfec2c8ef/docs/lab/m5cardputer-adv/m5cardputer-adv__meshtastic-adv/20261203T134806Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/anton-vinogradov/meshtastic-adv
  verified: '2026-11-15'
- field: board
  url: https://github.com/anton-vinogradov/meshtastic-adv
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/anton-vinogradov/meshtastic-adv/releases/download/v1.1.2/meshtastic-adv-cardputer-adv-merged.bin
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/2d11b3724f7b96972d8eb23a6e5e75ddfec2c8ef/docs/lab/m5cardputer-adv/m5cardputer-adv__meshtastic-adv/20261203T134806Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/anton-vinogradov/meshtastic-adv/releases/download/v1.1.2/meshtastic-adv-cardputer-adv-merged.bin
  verified: '2026-12-03'
---

meshtastic-adv on the M5Stack Cardputer-Adv (ESP32-S3). `unverified`.

The project's own repository description targets the Cardputer ADV. That is source evidence of intended support,
not proof that today's code builds or runs: it has not been tested on hardware for this atlas.
