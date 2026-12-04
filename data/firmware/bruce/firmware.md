---
id: bruce
type: firmware
name: Bruce
seo_title: "Bruce \u2014 ESP32/ESP32-S3 pentest firmware & flash guide"
url: https://github.com/BruceDevices/firmware
category: pentest
maintainer: brucedevices
license: AGPL-3.0
socs:
- esp32
- esp32-c5
- esp32-c6
- esp32-s3
distribution:
- releases
- web-flasher
- esp-web-tools
- m5burner
capabilities:
- wifi
- ble
- sub-ghz
- rfid-nfc
- ir
- badusb
requires:
- capability: wifi
  why: core Wi-Fi tools, on-chip
  board_signal: radio-wifi
- capability: ble
  why: core BLE tools, on-chip
  board_signal: radio-ble
- capability: native-usb
  why: BadUSB tools need native USB (esp32-s2/s3)
  board_signal: native-usb
- capability: sub-ghz
  why: sub-GHz tools need an on-board CC1101
  board_signal: null
- capability: rfid-nfc
  why: RFID/NFC tools need an on-board PN532
  board_signal: null
- capability: ir
  why: IR tools need an IR LED
  board_signal: null
not_required:
- capability: psram
  why: tool buffers fit SRAM
popularity:
  stars: 7172
  forks: 2408
  as_of: '2026-11-08'
  github_repo_id: 795166961
  github_as_of: '2026-11-08T01:00:55Z'
logo:
  kind: "site"
  url: "https://bruce.computer/img/bruce.png"
  sha256: "813010d50da3e210ad7fbca4f940b5ab84a363ac5bb52f894830dd96aab188f1"
  fetched: '2026-11-30'
sources:
- field: '*'
  url: https://github.com/BruceDevices/firmware
  verified: '2026-08-24'
- field: license
  url: https://raw.githubusercontent.com/BruceDevices/firmware/main/LICENSE
  verified: '2026-08-24'
- field: distribution
  url: https://bruce.computer/flasher
  verified: '2026-08-24'
- field: popularity
  url: https://github.com/BruceDevices/firmware
  verified: '2026-09-04'
- field: summary
  url: https://github.com/BruceDevices/firmware
  verified: '2026-09-20'
- field: popularity.forks
  url: https://github.com/BruceDevices/firmware
  verified: '2026-11-08'
- field: popularity.github_as_of
  url: https://github.com/BruceDevices/firmware
  verified: '2026-11-08'
- field: popularity.github_repo_id
  url: https://github.com/BruceDevices/firmware
  verified: '2026-11-08'
- field: popularity.stars
  url: https://github.com/BruceDevices/firmware
  verified: '2026-11-08'
- field: socs
  url: https://github.com/BruceDevices/firmware/blob/main/boards/arduino-nesso-n1/arduino-nesso-n1.ini#L12
  verified: '2026-11-30'
- field: logo
  url: "https://bruce.computer"
  verified: '2026-11-30'
summary: "Bruce is an ESP32\u2011based firmware that delivers a comprehensive suite\
  \ of offensive security tools\u2014including Wi\u2011Fi, Bluetooth, RF, RFID, IR,\
  \ FM, and scripting capabilities\u2014for fast, portable Red Team operations, and\
  \ it runs on many ESP32 devices such as M5Stack, Lilygo, and the custom RF REAPER\
  \ board."
readme_lang: en
readme_sha: 1628dc0783d9b3ab5608bd1de478d5bcd04ff73d70f082ac17282c928d1af7f4
---

# Bruce

Bruce is a versatile ESP32 firmware packed with offensive-security tools, built for portable
Red Team work. It runs on a range of M5Stack and LILYGO devices, and installs from the project's
own web flasher, from GitHub release binaries, or from the M5Burner store.
