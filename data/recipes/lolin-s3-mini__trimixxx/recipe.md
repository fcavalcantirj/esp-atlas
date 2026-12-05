---
id: lolin-s3-mini__trimixxx
type: recipe
board: lolin-s3-mini
firmware: trimixxx
status: unverified
chip_family: esp32-s3
notes: "trimixxx names this board as lolin_s3_mini in its release; derived from the repo's own build files, not verified on hardware."
sources:
- field: '*'
  url: https://github.com/usr-ein/TriMixxx
  verified: '2026-12-05'
- field: board
  url: https://github.com/usr-ein/trimixxx/blob/main/firmwares/trimixxx-midi/platformio.ini#L7
  verified: '2026-12-05'
---

# lolin-s3-mini x trimixxx

`trimixxx` declares `lolin_s3_mini` in its release; that name resolves to the catalogued board `lolin-s3-mini` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `lolin_s3_mini` — https://github.com/usr-ein/trimixxx/blob/main/firmwares/trimixxx-midi/platformio.ini#L7
