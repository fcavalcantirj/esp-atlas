---
id: tasmota
type: firmware
name: Tasmota
url: https://github.com/arendst/Tasmota
category: home
maintainer: arendst
license: GPL-3.0
socs:
- esp32
- esp32-c2
- esp32-c3
- esp32-c5
- esp32-c6
- esp32-c61
- esp32-p4
- esp32-s2
- esp32-s3
distribution:
- releases
- web-flasher
capabilities:
- wifi
- mqtt
- on-device-web-ui
- ota
requires:
- capability: wifi
  why: serves its configuration web UI and MQTT/HTTP control over Wi-Fi
  board_signal: radio-wifi
not_required:
- capability: display
  why: fully configurable headless over its web UI; a screen is optional (some device
    templates add one)
popularity:
  stars: 24969
  forks: 5208
  as_of: '2026-11-07'
  github_repo_id: 80286288
  github_as_of: '2026-11-07T15:00:55Z'
logo:
  kind: "readme-image"
  url: "https://raw.githubusercontent.com/arendst/Tasmota/cf3e2595eb3cb86908c8c6ed515e0a424e2c79fc/tools/logo/TASMOTA_FullLogo_Vector.svg"
  sha: "cf3e2595eb3cb86908c8c6ed515e0a424e2c79fc"
sources:
- field: '*'
  url: https://github.com/arendst/Tasmota
  verified: '2026-08-26'
- field: socs
  url: https://github.com/arendst/Tasmota/releases/tag/v15.6.0
  verified: '2026-08-26'
- field: distribution
  url: https://tasmota.github.io/install/
  verified: '2026-08-26'
- field: popularity
  url: https://github.com/arendst/Tasmota
  verified: '2026-09-01'
- field: socs
  url: https://github.com/arendst/Tasmota/blob/development/platformio_tasmota_env32.ini#L82
  verified: '2026-09-10'
- field: socs
  url: https://github.com/arendst/Tasmota/blob/development/platformio_tasmota_env32.ini#L151
  verified: '2026-09-10'
- field: socs
  url: https://github.com/arendst/Tasmota/blob/development/platformio_tasmota_env32.ini#L261
  verified: '2026-09-10'
- field: summary
  url: https://github.com/arendst/Tasmota
  verified: '2026-09-20'
- field: socs
  url: https://github.com/arendst/Tasmota/blob/development/platformio_tasmota_env32.ini#L273
  verified: '2026-10-18'
- field: popularity.forks
  url: https://github.com/arendst/Tasmota
  verified: '2026-11-07'
- field: popularity.github_as_of
  url: https://github.com/arendst/Tasmota
  verified: '2026-11-07'
- field: popularity.github_repo_id
  url: https://github.com/arendst/Tasmota
  verified: '2026-11-07'
- field: popularity.stars
  url: https://github.com/arendst/Tasmota
  verified: '2026-11-07'
- field: logo
  url: "https://github.com/arendst/Tasmota/blob/cf3e2595eb3cb86908c8c6ed515e0a424e2c79fc/README.md"
  verified: '2026-11-30'
summary: "Tasmota is an alternative open\u2011source firmware for ESP8266 and ESP32\
  \ based devices that offers easy web\u2011UI configuration, OTA updates, automation\
  \ via timers or rules, and fully local control through MQTT, HTTP, Serial or KNX."
readme_lang: en
readme_sha: 93a3ae09cfe20927e3ffed9b92db9f9b9e625e63bf031145e36e8b3a67c27578
---

# Tasmota

Tasmota is a mature, generic ESP32/ESP8266 firmware for local, cloud-free control over
MQTT, HTTP, Serial or KNX, configured through an on-device web UI with OTA updates and a
rules engine. The `v15.6.0` release ships generic `tasmota32*` binaries per SoC family
(`tasmota32`, `tasmota32s2`, `tasmota32s3`, `tasmota32c3`, `tasmota32c6`, plus per-language
variants) with no board-specific pin mapping required.

Discovered via the Launcher/M5Burner catalog (`api.launcherhub.net/giveMeTheList`),
with-code gated on its GitHub repo per SPEC-discovery.md. `status: unverified` on the
linked recipe; trust-tier promotion is human-only.
