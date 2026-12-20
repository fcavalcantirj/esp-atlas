# m5stack doc-page fixtures (download_mode resolver)

Each file is the page exactly as `docs.m5stack.com` served it (plain GET, the backfill's own User-Agent), fetched
2026-12-16 for demand work `resolver-bd89e838b9e40c067108c5df`. Never edit their content.

| Fixture | URL | What it states |
| --- | --- | --- |
| `m5atoms3.html` | https://docs.m5stack.com/en/core/AtomS3 | a `tip` box titled "Download Mode" |
| `m5atoms3-lite.html` | https://docs.m5stack.com/en/core/AtomS3%20Lite | a `tip` box titled "Download Mode " |
| `m5cardputer.html` | https://docs.m5stack.com/en/core/Cardputer | an `<h3 id="download-mode">` section |
| `m5nanoc6.html` | https://docs.m5stack.com/en/core/M5NanoC6 | an `<h3 id="download-mode">` section |
| `m5stick-cplus2.html` | https://docs.m5stack.com/en/core/M5StickC%20PLUS2 | no download-mode section (the negative) |

## usb_serial resolver

Fetched 2026-12-20 the same way (plain GET, the backfill's own User-Agent) for demand work
`resolver-4159ba53d429e79a2ec02bf0`. Never edit their content.

| Fixture | URL | What it states |
| --- | --- | --- |
| `m5atom-lite.html` | https://docs.m5stack.com/en/core/ATOM%20Lite | a "USB Driver" section naming the FTDI VCP driver |
| `m5stick-c.html` | https://docs.m5stack.com/en/core/m5stickc | a "USB Driver" section naming the FTDI driver |
| `m5stick-cplus.html` | https://docs.m5stack.com/en/core/m5stickc_plus | a "USB Driver" section naming the FTDI driver |
| `m5stack-core.html` | https://docs.m5stack.com/en/core/basic | a "USB Driver" section naming two chip versions, CP2104 and CH9102 (the negative) |

The 2026-12-16 fixtures above serve as negatives too: `m5atoms3.html` has no "USB Driver" section, and
`m5stick-cplus2.html` names CH9102 in its section and another product's CH552 in its comparison table.
