---
id: lilygo-t-watch-s3__wadamesh
type: recipe
board: lilygo-t-watch-s3
firmware: wadamesh
status: unverified
chip_family: esp32-s3
flash:
  method: release-bin
notes: "wadamesh names this board as twatch-s3 in its release (asset wadamesh-twatch-s3.bin) (release beta_112); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-watch-s3."
sources:
- field: '*'
  url: https://github.com/ALLFATHER-BV/wadamesh
  verified: '2026-12-12'
- field: board
  url: https://github.com/ALLFATHER-BV/wadamesh/releases/tag/beta_112
  verified: '2026-12-12'
---

# lilygo-t-watch-s3 x wadamesh

`wadamesh` declares `twatch-s3` in its release; that name resolves to the catalogued board `lilygo-t-watch-s3` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `twatch-s3` — https://github.com/ALLFATHER-BV/wadamesh/releases/download/beta_112/wadamesh-twatch-s3.bin
