# lolin (wemos) doc-page and tutorial fixtures (download_mode resolver)

Each file is a page of LOLIN's documentation site exactly as `www.wemos.cc` served it (plain GET, the backfill's own
User-Agent `esp-atlas-jr/0.1 (+https://esp-atlas.com; board-backfill bot)`, no redirect), fetched 2026-12-31 for demand
work `resolver-42dd75d4a3026e60c4b17fae`. Never edit their content.

The board pages (`lolin-<board>.html`) are the url each board record cites for the whole record (`field: '*'`). None of
them states how to enter download mode; each names its series' tutorials in its "Tutorials" section, one of them "Get
started with Arduino [<series> series]". The tutorial pages (`get_started_with_*.html`) are those series pages.

| Fixture | URL | What it states |
| --- | --- | --- |
| `lolin-c3-mini.html` | https://www.wemos.cc/en/latest/c3/c3_mini.html | Tutorials: "Get started with Arduino [C3 series]" |
| `lolin-d32.html` | https://www.wemos.cc/en/latest/d32/d32.html | Tutorials: "Get started with Arduino [D32 series]" |
| `lolin-d32-pro.html` | https://www.wemos.cc/en/latest/d32/d32_pro.html | Tutorials: "Get started with Arduino [D32 series]" |
| `lolin-s2-mini.html` | https://www.wemos.cc/en/latest/s2/s2_mini.html | Tutorials: "Get started with Arduino [S2 series]" |
| `lolin-s3.html` | https://www.wemos.cc/en/latest/s3/s3.html | Tutorials: "Get started with Arduino [S3 series]" |
| `lolin-s3-mini.html` | https://www.wemos.cc/en/latest/s3/s3_mini.html | Tutorials: "Get started with Arduino [S3 series]" |
| `get_started_with_arduino_c3.html` | https://www.wemos.cc/en/latest/tutorials/c3/get_started_with_arduino_c3.html | "Upload Code": "Make C3 boards into Device Firmware Upgrade (DFU) mode." then Hold on Button 9 / Press Button Reset / Release Button 9 |
| `get_started_with_arduino_s2.html` | https://www.wemos.cc/en/latest/tutorials/s2/get_started_with_arduino_s2.html | "Upload Code": "Make S2 boards into Device Firmware Upgrade (DFU) mode." then Hold on Button 0 / Press Button Reset / Release Button 0 |
| `get_started_with_arduino_d32.html` | https://www.wemos.cc/en/latest/tutorials/d32/get_started_with_arduino_d32.html | no way into the mode (a negative) |
| `get_started_with_arduino_s3.html` | https://www.wemos.cc/en/latest/tutorials/s3/get_started_with_arduino_s3.html | no way into the mode (a negative) |
| `get_started_with_circuitpython_c3.html` | https://www.wemos.cc/en/latest/tutorials/c3/get_started_with_circuitpython_c3.html | the C3 series page saying "Make S2 boards into Device Firmware Upgrade (DFU) mode." (another series: a negative) |

sha256 of each file as fetched:

```
f5273d4a6348419e4208989a052384e680661f6b2daf904e33a561da316f3ace  get_started_with_arduino_c3.html
3633bd110f89fded4a61232a2127db1527e3741c710121a873773f409b8caf4c  get_started_with_arduino_d32.html
c5dcc759c7358b1abae1a1c01a1a1d2bf465f32ebb2bf4e5cfe39111364f8504  get_started_with_arduino_s2.html
c8e07819b409c28177d9b99265002211bcc5456049c65a1294dfa78ba54865ae  get_started_with_arduino_s3.html
8e1fac3be0a0279fa7d81487ad5a634945e3d1688dc53a55c74e30f5845b539f  get_started_with_circuitpython_c3.html
0a86282dc97a2b43024373f15f99e4d9bc2b9bc9a34a06106a47a0d8fe18aa35  lolin-c3-mini.html
abb0267f39e2fc1f7638e3fdd47ab377b06812ebeaca52fb6a07f8072067ac1f  lolin-d32.html
edf8c36f69a10963ce82aec3f51faa45234bfea7fc4c9c08acf2123f8790a067  lolin-d32-pro.html
76ccf16ccea1dbbe79c5066d25525665d555b45cb83f482aef30836d4b29fc12  lolin-s2-mini.html
ce3563759d33a36ff6b5c5f67d7d29f8d8e621799b7da21e634b3c103d91efa1  lolin-s3.html
5de4d3b2a8322588e9ab435dd1427b1752dfbb174ee7f2b62a454cb9799844b1  lolin-s3-mini.html
```
