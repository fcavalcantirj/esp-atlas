---
id: m5cardputer-adv__archy-radio
type: recipe
board: m5cardputer-adv
firmware: archy-radio
status: unverified
chip_family: esp32-s3
notes: "archy-radio names this board as Cardputer-Adv in its repository name/description; named in the repository itself, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer-adv."
flash:
  method: release-bin
  bin_url: https://github.com/othex-labs/archy-radio/releases/download/v1.2.1/ArchyRadio-merged.bin
  offset: '0x0'
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-16'
  version: 'v1.2.1'
  asset_url: 'https://github.com/othex-labs/archy-radio/releases/download/v1.2.1/ArchyRadio-merged.bin'
  sha256: '6aac5ec18308c6f05063200ac7eb8cf1f1c1ded0e067a39ffb31d55d1748df1a'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/ee416b6fd1b9d6e716b482cfef8f7f5f1f92261e/docs/lab/m5cardputer-adv/m5cardputer-adv__archy-radio/20261216T053112Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/othex-labs/archy-radio
  verified: '2026-12-04'
- field: board
  url: https://github.com/othex-labs/archy-radio
  verified: '2026-12-04'
- field: tested.asset_url
  url: https://github.com/othex-labs/archy-radio/releases/download/v1.2.1/ArchyRadio-merged.bin
  verified: '2026-12-16'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/ee416b6fd1b9d6e716b482cfef8f7f5f1f92261e/docs/lab/m5cardputer-adv/m5cardputer-adv__archy-radio/20261216T053112Z.log
  verified: '2026-12-16'
- field: flash.bin_url
  url: https://github.com/othex-labs/archy-radio/releases/download/v1.2.1/ArchyRadio-merged.bin
  verified: '2026-12-16'
---

# m5cardputer-adv x archy-radio

`archy-radio` declares `Cardputer-Adv` in its repository name/description; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 0 repo: `Cardputer-Adv` — https://github.com/othex-labs/archy-radio
