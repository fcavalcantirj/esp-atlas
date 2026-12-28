---
id: m5cardputer-adv__claude-desktop-buddy-cardputer
type: recipe
board: m5cardputer-adv
firmware: claude-desktop-buddy-cardputer
status: unverified
chip_family: esp32-s3
flash:
  env: "cardputer-adv"
  bin_url: https://github.com/y88huang/claude-desktop-buddy-cardputer/releases/download/v1.0.0/claude-buddy-cardputer-v1.0.0.bin
  offset: '0x0'
notes: "claude-desktop-buddy-cardputer names this board as m5stack-stamps3 in its platformio.ini (env cardputer-adv); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer-adv."
tested:
  status: 'boots'
  via: 'lab'
  as_of: '2026-12-28'
  version: 'v1.0.0'
  asset_url: 'https://github.com/y88huang/claude-desktop-buddy-cardputer/releases/download/v1.0.0/claude-buddy-cardputer-v1.0.0.bin'
  sha256: 'f880dc30b6f976db63547ecc1b2fcbe8d48308082f9e9423de9aefaf19d232e2'
  offset: '0x0'
  board_serial: '70:AF:09:DF:B4:FC'
  log_url: 'https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/2c95b2d8b86c5f45f150785e49eb78b5ce8a8b3e/docs/lab/m5cardputer-adv/m5cardputer-adv__claude-desktop-buddy-cardputer/20261228T051926Z.log'
  capture_seconds: 30
  resets: 1
sources:
- field: '*'
  url: https://github.com/y88huang/claude-desktop-buddy-cardputer
  verified: '2026-12-27'
- field: flash.env
  url: https://github.com/y88huang/claude-desktop-buddy-cardputer/blob/main/platformio.ini#L19
  verified: '2026-12-27'
- field: board
  url: https://github.com/y88huang/claude-desktop-buddy-cardputer/blob/main/platformio.ini#L19
  verified: '2026-12-27'
- field: tested.asset_url
  url: https://github.com/y88huang/claude-desktop-buddy-cardputer/releases/download/v1.0.0/claude-buddy-cardputer-v1.0.0.bin
  verified: '2026-12-28'
- field: tested.log_url
  url: https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/2c95b2d8b86c5f45f150785e49eb78b5ce8a8b3e/docs/lab/m5cardputer-adv/m5cardputer-adv__claude-desktop-buddy-cardputer/20261228T051926Z.log
  verified: '2026-12-28'
- field: flash.bin_url
  url: https://github.com/y88huang/claude-desktop-buddy-cardputer/releases/download/v1.0.0/claude-buddy-cardputer-v1.0.0.bin
  verified: '2026-12-28'
---

# m5cardputer-adv x claude-desktop-buddy-cardputer

`claude-desktop-buddy-cardputer` declares `m5stack-stamps3` in its platformio.ini; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stack-stamps3` — https://github.com/y88huang/claude-desktop-buddy-cardputer/blob/main/platformio.ini#L19
