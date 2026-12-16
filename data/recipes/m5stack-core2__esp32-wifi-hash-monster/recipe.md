---
id: m5stack-core2__esp32-wifi-hash-monster
type: recipe
board: m5stack-core2
firmware: esp32-wifi-hash-monster
status: unverified
chip_family: esp32
flash:
  env: "m5stack-core2"
notes: "esp32-wifi-hash-monster names this board as m5stack-core2 in its platformio.ini (env m5stack-core2); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names m5stack-core2."
sources:
- field: '*'
  url: https://github.com/G4lile0/ESP32-WiFi-Hash-Monster
  verified: '2026-12-15'
- field: flash.env
  url: https://github.com/G4lile0/ESP32-WiFi-Hash-Monster/blob/master/platformio.ini#L59
  verified: '2026-12-15'
- field: board
  url: https://github.com/G4lile0/ESP32-WiFi-Hash-Monster/blob/master/platformio.ini#L59
  verified: '2026-12-15'
---

# m5stack-core2 x esp32-wifi-hash-monster

`esp32-wifi-hash-monster` declares `m5stack-core2` in its platformio.ini; that name resolves to the catalogued board `m5stack-core2` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `m5stack-core2` — https://github.com/G4lile0/ESP32-WiFi-Hash-Monster/blob/master/platformio.ini#L59
