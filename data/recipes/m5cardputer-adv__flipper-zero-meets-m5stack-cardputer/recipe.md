---
id: m5cardputer-adv__flipper-zero-meets-m5stack-cardputer
type: recipe
board: m5cardputer-adv
firmware: flipper-zero-meets-m5stack-cardputer
status: unverified
chip_family: esp32-s3
notes: "flipper-zero-meets-m5stack-cardputer names this board as cardputer_adv in its CI matrix; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5cardputer-adv."
sources:
- field: '*'
  url: https://github.com/ElicoftZ/Flipper-Zero-meets-M5Stack-Cardputer
  verified: '2026-12-15'
- field: board
  url: https://github.com/ElicoftZ/Flipper-Zero-meets-M5Stack-Cardputer/blob/Main/.github/workflows/build.yml
  verified: '2026-12-15'
---

# m5cardputer-adv x flipper-zero-meets-m5stack-cardputer

`flipper-zero-meets-m5stack-cardputer` declares `cardputer_adv` in its CI matrix; that name resolves to the catalogued board `m5cardputer-adv` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 3 ci: `cardputer_adv` — https://github.com/ElicoftZ/Flipper-Zero-meets-M5Stack-Cardputer/blob/Main/.github/workflows/build.yml
