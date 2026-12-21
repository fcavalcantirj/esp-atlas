---
id: heltec-wireless-paper__meshcom-firmware
type: recipe
board: heltec-wireless-paper
firmware: meshcom-firmware
status: unverified
chip_family: esp32-s3
flash:
  method: release-bin
notes: "meshcom-firmware names this board as wireless-paper in its release (asset wireless-paper.bin) (release v4.41a.12.20.P); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names heltec-wireless-paper."
sources:
- field: '*'
  url: https://github.com/icssw-org/MeshCom-Firmware
  verified: '2026-12-21'
- field: board
  url: https://github.com/icssw-org/MeshCom-Firmware/releases/tag/v4.41a.12.20.P
  verified: '2026-12-21'
---

# heltec-wireless-paper x meshcom-firmware

`meshcom-firmware` declares `wireless-paper` in its release; that name resolves to the catalogued board `heltec-wireless-paper` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `wireless-paper` — https://github.com/icssw-org/MeshCom-Firmware/releases/download/v4.41a.12.20.P/wireless-paper.bin
