---
id: esp32-s3-devkitc-1__aircannect
type: recipe
board: esp32-s3-devkitc-1
firmware: aircannect
status: build-target
chip_family: esp32-s3
claim:
  kind: pio-env
  repo:
    slug: m-kozlowski/aircannect
    id: 1226646366
  sha: ff7e535c547e7d90f01af9f8cdf419915e08e8fd
  env: waveshare-esp32s3-geek
  board_id: esp32-s3-devkitc1-n16r2
  platformio_version: 6.2.0
  platform:
    spec: https://github.com/pioarduino/platform-espressif32/releases/download/55.03.37/platform-espressif32.zip
    package_digest: ffce4a512581abd417c42edf2695a3b49e8b1447849847d3f62d0db695da9efc
    manifest_digest: 43f5b3fe03ab8201de381bd1c8452d684ed19e26c8f02ab0f494b29b466de12e
  files:
  - path: platformio.ini
    blob: 1b183d2087a47efb02efddb4ed1279f01da0a538
  sections:
  - name: env:waveshare-esp32s3-geek
    file: platformio.ini
    line: 134
  - name: aircannect-esp32s3
    file: platformio.ini
    line: 31
  - name: usb-device
    file: platformio.ini
    line: 115
  - name: sdmmc
    file: platformio.ini
    line: 108
  - name: dependencies
    file: platformio.ini
    line: 13
sources:
- field: claim
  url: https://github.com/m-kozlowski/aircannect/blob/ff7e535c547e7d90f01af9f8cdf419915e08e8fd/platformio.ini#L134
  verified: '2026-12-16'
---

# esp32-s3-devkitc-1 x aircannect

At commit `ff7e535`, PlatformIO 6.2.0 resolves the environment `waveshare-esp32s3-geek` of `m-kozlowski/aircannect` to the board option `esp32-s3-devkitc1-n16r2`, which is this board's definition. Configuration only: not built or tested on hardware.
