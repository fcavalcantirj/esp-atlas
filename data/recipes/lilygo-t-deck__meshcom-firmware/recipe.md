---
id: lilygo-t-deck__meshcom-firmware
type: recipe
board: lilygo-t-deck
firmware: meshcom-firmware
status: unverified
chip_family: esp32-s3
flash:
  method: release-bin
notes: "meshcom-firmware names this board as t_deck in its release (asset t_deck.bin) (release v4.41a.12.20.P); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-deck."
sources:
- field: '*'
  url: https://github.com/icssw-org/MeshCom-Firmware
  verified: '2026-12-21'
- field: board
  url: https://github.com/icssw-org/MeshCom-Firmware/releases/tag/v4.41a.12.20.P
  verified: '2026-12-21'
- field: board
  url: https://github.com/icssw-org/MeshCom-Firmware/blob/dev/variants/t_deck/platformio.ini#L3
  verified: '2026-12-21'
- field: board
  url: https://github.com/icssw-org/MeshCom-Firmware/blob/dev/variants/t_deck_plus/platformio.ini#L3
  verified: '2026-12-21'
---

# lilygo-t-deck x meshcom-firmware

`meshcom-firmware` declares `t_deck` in its release; that name resolves to the catalogued board `lilygo-t-deck` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `t_deck` — https://github.com/icssw-org/MeshCom-Firmware/releases/download/v4.41a.12.20.P/t_deck.bin
- rank 2 platformio: `T-Deck` — https://github.com/icssw-org/MeshCom-Firmware/blob/dev/variants/t_deck/platformio.ini#L3
- rank 2 platformio: `T-Deck` — https://github.com/icssw-org/MeshCom-Firmware/blob/dev/variants/t_deck_plus/platformio.ini#L3
