---
id: m5cardputer-adv__lora-tunnel
type: recipe
board: m5cardputer-adv
firmware: lora-tunnel
status: unverified
chip_family: esp32-s3
notes: "lora-tunnel names this board as Cardputer-Adv in its repository name/description; named in the repository itself, not verified on hardware. Evidence check v2 PASS — named: the source names m5cardputer-adv."
flash:
  method: release-bin
  bin_url: https://github.com/valleytechsolutions/LORA-Tunnel/releases/download/v0.6.1/LORA-Tunnel-0.6.1-Cardputer-ADV-LoRa1262-FACTORY-0x0.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-03'
  version: 'v0.6.1'
  asset_url: 'https://github.com/valleytechsolutions/LORA-Tunnel/releases/download/v0.6.1/LORA-Tunnel-0.6.1-Cardputer-ADV-LoRa1262-FACTORY-0x0.bin'
  sha256: '78d90fb7e51dfa54770b6b319054965f2683c0bba747c6b4ddcf4341cfb5c48e'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/01e0b2ff273364a53f599c1dd6a9c43cbd667777/docs/lab/m5cardputer-adv/m5cardputer-adv__lora-tunnel/20261203T135825Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/valleytechsolutions/LORA-Tunnel
  verified: '2026-11-15'
- field: board
  url: https://github.com/valleytechsolutions/LORA-Tunnel
  verified: '2026-11-15'
- field: tested.asset_url
  url: https://github.com/valleytechsolutions/LORA-Tunnel/releases/download/v0.6.1/LORA-Tunnel-0.6.1-Cardputer-ADV-LoRa1262-FACTORY-0x0.bin
  verified: '2026-12-03'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/01e0b2ff273364a53f599c1dd6a9c43cbd667777/docs/lab/m5cardputer-adv/m5cardputer-adv__lora-tunnel/20261203T135825Z.log
  verified: '2026-12-03'
- field: flash.bin_url
  url: https://github.com/valleytechsolutions/LORA-Tunnel/releases/download/v0.6.1/LORA-Tunnel-0.6.1-Cardputer-ADV-LoRa1262-FACTORY-0x0.bin
  verified: '2026-12-03'
---

# m5cardputer-adv x lora-tunnel

`lora-tunnel` declares `Cardputer-Adv` in its repository name/description; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 0 repo: `Cardputer-Adv` — https://github.com/valleytechsolutions/LORA-Tunnel
