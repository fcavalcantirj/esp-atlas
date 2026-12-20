---
id: lilygo-t-beam-supreme__meshcaching
type: recipe
board: lilygo-t-beam-supreme
firmware: meshcaching
status: unverified
chip_family: esp32-s3
notes: "meshcaching names this board as lilygo_tbeam_supreme in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-beam-supreme."
sources:
- field: '*'
  url: https://github.com/tutoduino/meshcaching
  verified: '2026-12-20'
- field: board
  url: https://github.com/tutoduino/meshcaching/blob/main/platformio.ini#L115
  verified: '2026-12-20'
---

# lilygo-t-beam-supreme x meshcaching

`meshcaching` declares `lilygo_tbeam_supreme` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-beam-supreme` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `lilygo_tbeam_supreme` — https://github.com/tutoduino/meshcaching/blob/main/platformio.ini#L115
