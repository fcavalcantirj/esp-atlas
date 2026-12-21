---
id: heltec-wireless-tracker__meshcom-firmware
type: recipe
board: heltec-wireless-tracker
firmware: meshcom-firmware
status: unverified
chip_family: esp32-s3
flash:
  method: release-bin
notes: "meshcom-firmware names this board as heltec_wireless_tracker in its release (asset heltec_wireless_tracker.bin) (release v4.41a.12.20.P); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names heltec-wireless-tracker."
sources:
- field: '*'
  url: https://github.com/icssw-org/MeshCom-Firmware
  verified: '2026-12-21'
- field: board
  url: https://github.com/icssw-org/MeshCom-Firmware/releases/tag/v4.41a.12.20.P
  verified: '2026-12-21'
- field: board
  url: https://github.com/icssw-org/MeshCom-Firmware/blob/dev/variants/heltec_wireless_tracker/platformio.ini#L3
  verified: '2026-12-21'
---

# heltec-wireless-tracker x meshcom-firmware

`meshcom-firmware` declares `heltec_wireless_tracker` in its release; that name resolves to the catalogued board `heltec-wireless-tracker` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `heltec_wireless_tracker` — https://github.com/icssw-org/MeshCom-Firmware/releases/download/v4.41a.12.20.P/heltec_wireless_tracker.bin
- rank 2 platformio: `heltec_wifi_lora_32_V3` — https://github.com/icssw-org/MeshCom-Firmware/blob/dev/variants/heltec_wireless_tracker/platformio.ini#L3
