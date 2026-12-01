---
id: m5cardputer-adv__launcher
type: recipe
board: m5cardputer-adv
firmware: launcher
status: known-good
chip_family: esp32-s3
firmware_version: 2.8.0
verified_by: esp-atlas hardware lab (operator-run, Cardputer-ADV serial 70:AF:09:DF:B4:FC)
verified_at: '2026-11-30'
flash:
  method: release-bin
  bin_url: https://github.com/bmorcelli/Launcher/releases/download/2.8.0/Launcher-m5stack-cardputer.bin
  offset: '0x0'
notes: "Launcher names the ADV as supported hardware in its README changelog (\"Fixed M5Stack Cardputer ADV keyboard not adding '*' and '('\"; \"Fixed Longpress on Cardputer ADV\"); the Cardputer and the Cardputer ADV share the m5stack-cardputer asset. Flashed on a real Cardputer-ADV on 2026-11-30 in the esp-atlas lab (operator-run): wrote the 2.8.0 asset at 0x0; it booted with \"Press the button to enter the Launcher!\", 1 reset, 0 panics."
sources:
- field: 'flash.bin_url'
  url: https://github.com/bmorcelli/Launcher/releases/download/2.8.0/Launcher-m5stack-cardputer.bin
  verified: '2026-11-30'
- field: '*'
  url: https://github.com/bmorcelli/Launcher
  verified: '2026-11-30'
---

# m5cardputer-adv x launcher

Launcher names the Cardputer ADV in its README changelog and ships one Cardputer binary for both the Cardputer and the ADV; the 2.8.0 asset booted on a real Cardputer-ADV in the esp-atlas lab on 2026-11-30.
