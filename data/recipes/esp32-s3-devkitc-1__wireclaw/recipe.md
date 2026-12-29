---
id: esp32-s3-devkitc-1__wireclaw
type: recipe
board: esp32-s3-devkitc-1
firmware: wireclaw
status: build-target
chip_family: esp32-s3
claim:
  kind: pio-env
  repo:
    slug: M64GitHub/WireClaw
    id: 1153888488
  sha: ad846145de0c05e0be6bd36202fb01ae2b37374c
  env: esp32-s3
  board_id: esp32-s3-devkitc-1
  platformio_version: 6.2.0
  platform:
    spec: https://github.com/pioarduino/platform-espressif32/releases/download/stable/platform-espressif32.zip
    package_digest: f8ccd75d5ca1668a0c820980fe976244076cd64be95f0d079aab72634e8ccfe6
    manifest_digest: 63b545b61c291bd897cb00a8ff5316e0ca0e0579add9f7d70d01415a11159415
  files:
  - path: platformio.ini
    blob: ea1b3b3dd3ae2358c9ae2672bdede1f6eaba9922
  sections:
  - name: env:esp32-s3
    file: platformio.ini
    line: 27
  - name: env
    file: platformio.ini
    line: 13
sources:
- field: claim
  url: https://github.com/M64GitHub/WireClaw/blob/ad846145de0c05e0be6bd36202fb01ae2b37374c/platformio.ini#L27
  verified: '2026-12-29'
---

# esp32-s3-devkitc-1 x wireclaw

At commit `ad84614`, PlatformIO 6.2.0 resolves the environment `esp32-s3` of `M64GitHub/WireClaw` to the board option `esp32-s3-devkitc-1`, which is this board's definition. Configuration only: not built or tested on hardware.
