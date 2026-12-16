---
id: m5stack-core2__clawdmeter
type: recipe
board: m5stack-core2
firmware: clawdmeter
status: unverified
chip_family: esp32
flash:
  method: release-bin
notes: "clawdmeter names this board as m5stack_core2 in its release (asset m5stack_core2-v2.8.0.bin) (release v2.8.0); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stack-core2."
sources:
- field: '*'
  url: https://github.com/HermannBjorgvin/Clawdmeter
  verified: '2026-12-15'
- field: board
  url: https://github.com/HermannBjorgvin/Clawdmeter/releases/tag/v2.8.0
  verified: '2026-12-15'
---

# m5stack-core2 x clawdmeter

`clawdmeter` declares `m5stack_core2` in its release; that name resolves to the catalogued board `m5stack-core2` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 1 asset: `m5stack_core2` — https://github.com/HermannBjorgvin/Clawdmeter/releases/download/v2.8.0/m5stack_core2-v2.8.0.bin
