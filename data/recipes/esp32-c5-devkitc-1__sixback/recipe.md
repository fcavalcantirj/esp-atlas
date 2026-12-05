---
id: esp32-c5-devkitc-1__sixback
type: recipe
board: esp32-c5-devkitc-1
firmware: sixback
status: build-target
chip_family: esp32-c5
claim:
  kind: pio-env
  repo:
    slug: tostmann/SixBack
    id: 1240850998
  sha: b9262ba657f4accf1f6390e76d70ca7ab7e70e50
  env: c5
  board_id: esp32-c5-devkitc1-n4
  platformio_version: 6.2.0
  platform:
    spec: https://github.com/pioarduino/platform-espressif32/releases/download/55.03.37/platform-espressif32.zip
    package_digest: ffce4a512581abd417c42edf2695a3b49e8b1447849847d3f62d0db695da9efc
    manifest_digest: 5c5cd02507ddd8f19584cd4be6b893bfb77c130e7af42fbf79e3b665d75c6d30
  files:
  - path: platformio.ini
    blob: 89e72c1f733238c1563253017d0cad35d5eede1d
  sections:
  - name: env:c5
    file: platformio.ini
    line: 266
  - name: common
    file: platformio.ini
    line: 12
  - name: platformio
    file: platformio.ini
    line: 1
sources:
- field: claim
  url: https://github.com/tostmann/SixBack/blob/b9262ba657f4accf1f6390e76d70ca7ab7e70e50/platformio.ini#L266
  verified: '2026-12-05'
---

# esp32-c5-devkitc-1 x sixback

At commit `b9262ba`, PlatformIO 6.2.0 resolves the environment `c5` of `tostmann/SixBack` to the board option `esp32-c5-devkitc1-n4`, which is this board's definition. Configuration only: not built or tested on hardware.
