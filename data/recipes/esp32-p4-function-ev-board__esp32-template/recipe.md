---
id: esp32-p4-function-ev-board__esp32-template
type: recipe
board: esp32-p4-function-ev-board
firmware: esp32-template
status: build-target
chip_family: esp32-p4
claim:
  kind: pio-env
  repo:
    slug: mcuw/ESP32-template
    id: 613261284
  sha: 98b0d49dcbf8019dc206fa43bcdb8662c2d76431
  env: esp32_p4_evboard
  board_id: esp32-p4-evboard
  platformio_version: 6.2.0
  platform:
    spec: https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip
    package_digest: f8ccd75d5ca1668a0c820980fe976244076cd64be95f0d079aab72634e8ccfe6
    manifest_digest: 3ea208ff313739a724e032cdccc0a9be44ec760e19f301b3fa319079f9ca6575
  files:
  - path: platformio.ini
    blob: 0a7c0d8da6c25f215ce7afb822ee9e71d74d7a13
  - path: extra_configs/lib_deps.ini
    blob: b22c6e3c3ff312b49e9d1497e75dac8311e0caa6
  - path: extra_configs/base_envs.ini
    blob: b52fe57780922b0a0283b212f3b3f77f3a014be4
  - path: extra_configs/extra.ini
    blob: 16499474f7b031893f0b8964142cec48a6560556
  sections:
  - name: env:esp32_p4_evboard
    file: platformio.ini
    line: 306
  - name: env
    file: platformio.ini
    line: 19
  - name: env
    file: extra_configs/lib_deps.ini
    line: 1
  - name: esp32p4
    file: extra_configs/base_envs.ini
    line: 35
sources:
- field: claim
  url: https://github.com/mcuw/ESP32-template/blob/98b0d49dcbf8019dc206fa43bcdb8662c2d76431/platformio.ini#L306
  verified: '2026-12-25'
---

# esp32-p4-function-ev-board x esp32-template

At commit `98b0d49`, PlatformIO 6.2.0 resolves the environment `esp32_p4_evboard` of `mcuw/ESP32-template` to the board option `esp32-p4-evboard`, which is this board's definition. Configuration only: not built or tested on hardware.
