# dfrobot wiki-page fixtures (download_mode resolver)

Each `<board-id>.html` is the board's page on DFRobot's wiki exactly as `wiki.dfrobot.com` served it (plain GET, the
backfill's own User-Agent `esp-atlas-jr/0.1 (+https://esp-atlas.com; board-backfill bot)`, no redirect), at the url the
board record cites for the whole record (`field: '*'`), fetched 2026-12-27 for demand work
`resolver-ec351679d206ce6166195ecc`. Never edit their content.

| Fixture | URL | What its FAQ (`<div class="faq">`) states |
| --- | --- | --- |
| `firebeetle-2-esp32-c6.html` | https://wiki.dfrobot.com/dfr1075/ | "Help, what will cause burning error?" answered under "How to solve" with the BOOT/RST steps |
| `firebeetle-2-esp32-s3.html` | https://wiki.dfrobot.com/dfr0975 | "What will cause burning error?" answered under "How to solve" with the BOOT/RST steps |
| `romeo-esp32-s3.html` | https://wiki.dfrobot.com/dfr0994 | the same entry twice, the same steps both times |
| `beetle-esp32-c3.html` | https://wiki.dfrobot.com/dfr0868/ | "Why burning error?" answered under "Resolutions" per board revision, V1.0.0 and V2.0.0 (a negative: two procedures) |
| `beetle-esp32-c6.html` | https://wiki.dfrobot.com/dfr1117/ | a serial-print entry only (a negative) |
| `firebeetle-2-esp32-e.html` | https://wiki.dfrobot.com/dfr0654/ | an SD-library entry about the serial monitor "after uploading the program", answered "Press RST button to reset and try again." (a reset, no BOOT), CH340-driver and board-link entries (a negative) |
| `firebeetle-esp32.html` | https://wiki.dfrobot.com/dfr0478/ | no FAQ section (a negative) |

sha256 of each file as fetched:

```
45fce36ded941719d586a1f7885c9d58fbe8b7c08c5acd0c3e5b83b25ac1f887  beetle-esp32-c3.html
4292981010b556f086b8afe2b96feedc52e5653c99163133710389a0fb33966f  beetle-esp32-c6.html
659fe3f4817774db44771aec89ab139d1a06181a53144956ef49cefdc4ca7258  firebeetle-2-esp32-c6.html
89ca9fb0ca19130c7fc6e1ea5a00c46ba3defac35a8e8559df041932f00e0fff  firebeetle-2-esp32-e.html
616de2eefb32f705c392a935f52efb7edb96cfee65a34f12dd4eb82cc810522f  firebeetle-2-esp32-s3.html
1a8e1f97f2911d7e2be25a02bd8b3cff591365726d6c6d779ed98d7941bd01d2  firebeetle-esp32.html
376c6f9cde0b583c58a174ed42fa08c87216a8161fa1e459e34075424c513c04  romeo-esp32-s3.html
```
