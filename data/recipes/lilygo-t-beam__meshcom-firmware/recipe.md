---
id: lilygo-t-beam__meshcom-firmware
type: recipe
board: lilygo-t-beam
firmware: meshcom-firmware
status: unverified
chip_family: esp32
flash:
  method: release-bin
notes: "meshcom-firmware names this board as ttgo_tbeam in its release (asset ttgo_tbeam.bin) (release v4.41a.12.20.P); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-beam."
sources:
- field: '*'
  url: https://github.com/icssw-org/MeshCom-Firmware
  verified: '2026-12-21'
- field: board
  url: https://github.com/icssw-org/MeshCom-Firmware/releases/tag/v4.41a.12.20.P
  verified: '2026-12-21'
- field: board
  url: https://github.com/icssw-org/MeshCom-Firmware/blob/dev/variants/ttgo_tbeam/platformio.ini#L3
  verified: '2026-12-21'
---

# lilygo-t-beam x meshcom-firmware

`meshcom-firmware` declares `ttgo_tbeam` in its release; that name resolves to the catalogued board `lilygo-t-beam` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `ttgo_tbeam` — https://github.com/icssw-org/MeshCom-Firmware/releases/download/v4.41a.12.20.P/ttgo_tbeam.bin
- rank 2 platformio: `ttgo-t-beam` — https://github.com/icssw-org/MeshCom-Firmware/blob/dev/variants/ttgo_tbeam/platformio.ini#L3
