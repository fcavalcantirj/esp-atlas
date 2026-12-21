---
id: lilygo-t-display__securegen
type: recipe
board: lilygo-t-display
firmware: securegen
status: unverified
chip_family: esp32
flash:
  env: "lilygo-t-display"
notes: "securegen names this board as lilygo-t-display in its platformio.ini (env lilygo-t-display); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names lilygo-t-display."
sources:
- field: '*'
  url: https://github.com/makepkg/SecureGen
  verified: '2026-12-21'
- field: flash.env
  url: https://github.com/makepkg/SecureGen/blob/master/platformio.ini#L46
  verified: '2026-12-21'
- field: board
  url: https://github.com/makepkg/SecureGen/blob/master/platformio.ini#L46
  verified: '2026-12-21'
- field: board
  url: https://github.com/makepkg/SecureGen/blob/master/.github/workflows/release-firmware.yml
  verified: '2026-12-21'
---

# lilygo-t-display x securegen

`securegen` declares `lilygo-t-display` in its platformio.ini; that name resolves to the catalogued board `lilygo-t-display` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `lilygo-t-display` — https://github.com/makepkg/SecureGen/blob/master/platformio.ini#L46
- rank 3 ci: `lilygo-t-display` — https://github.com/makepkg/SecureGen/blob/master/.github/workflows/release-firmware.yml
