---
id: heltec-wifi-kit-32__nightdriverstrip
type: recipe
board: heltec-wifi-kit-32
firmware: nightdriverstrip
status: unverified
chip_family: esp32
flash:
  env: "heltecdemo"
notes: "nightdriverstrip names this board as heltec_wifi_kit_32 in its platformio.ini (env heltecdemo); derived from the repo's own build files, not verified on hardware. Evidence check v4 PASS — named: the source names heltec-wifi-kit-32."
sources:
- field: '*'
  url: https://github.com/PlummersSoftwareLLC/NightDriverStrip
  verified: '2027-01-01'
- field: flash.env
  url: https://github.com/PlummersSoftwareLLC/NightDriverStrip/blob/main/platformio.ini#L151
  verified: '2027-01-01'
- field: board
  url: https://github.com/PlummersSoftwareLLC/NightDriverStrip/blob/main/platformio.ini#L151
  verified: '2027-01-01'
---

# heltec-wifi-kit-32 x nightdriverstrip

`nightdriverstrip` declares `heltec_wifi_kit_32` in its platformio.ini; that name resolves to the catalogued board `heltec-wifi-kit-32` (esp32). Status `unverified` until someone with the hardware confirms it.

- rank 2 platformio: `heltec_wifi_kit_32` — https://github.com/PlummersSoftwareLLC/NightDriverStrip/blob/main/platformio.ini#L151
- rank 2 platformio: `heltec_wifi_kit_32` — https://github.com/PlummersSoftwareLLC/NightDriverStrip/blob/main/platformio.ini#L151
