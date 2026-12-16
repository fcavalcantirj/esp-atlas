---
id: adafruit-feather-esp32-s3-reverse-tft__deskhog
type: recipe
board: adafruit-feather-esp32-s3-reverse-tft
firmware: deskhog
status: unverified
chip_family: esp32-s3
notes: "deskhog names this board as adafruit_feather_esp32s3_reversetft in its platformio.ini; derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names adafruit-feather-esp32-s3-reverse-tft."
sources:
- field: '*'
  url: https://github.com/PostHog/DeskHog
  verified: '2026-12-16'
- field: board
  url: https://github.com/posthog/deskhog/blob/main/platformio.ini#L14
  verified: '2026-12-16'
---

# adafruit-feather-esp32-s3-reverse-tft x deskhog

`deskhog` declares `adafruit_feather_esp32s3_reversetft` in its platformio.ini; that name resolves to the catalogued board `adafruit-feather-esp32-s3-reverse-tft` (esp32-s3). Status `unverified` until someone with the hardware confirms it.

- rank 1 platformio: `adafruit_feather_esp32s3_reversetft` — https://github.com/posthog/deskhog/blob/main/platformio.ini#L14
