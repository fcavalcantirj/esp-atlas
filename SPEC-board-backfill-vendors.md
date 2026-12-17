# SPEC — Non-Espressif board backfill (per-vendor First-Flash fields)

> **The finite ground is Espressif-shaped.** `jr/board_backfill.py` fills the First-Flash /
> physical board fields (`download_mode`, `usb_serial`, `getting_started`, `images`) — but only
> for `data/boards/espressif/*`, because its extractors key off the structured
> `docs.espressif.com/projects/esp-dev-kits` user guides. The other **73 of 90 boards** (m5stack,
> adafruit, lilygo, lolin, dfrobot, sparkfun, heltec, …) have **zero** of these fields. That is the
> entire reason the trend shows `getting_started`/`images`/`pinout`/`download_mode` stuck at
> ~17–19% (= the Espressif fraction). Empirically verified on `origin/main` @ 344befb, 2026-09-10.
> (Extends SPEC-data-completion.md and the board_backfill v1 scope; 2026-09-10.)

## What this is (and is not)
- **Deterministic, cite-or-omit backfill — never LLM synthesis.** Same contract as v1
  `board_backfill.py`: a field is written ONLY when extracted from a fetched, cited vendor page.
  Absence stays neutral; nothing is invented. This spec does **not** relax cite-or-omit.
- It **extends** `board_backfill.py`'s reach to non-Espressif vendors. It does **not** change the
  Espressif path, the field set, or the tick's allocator split.
- It is delivered **one vendor at a time** (divide & conquer). Each vendor is an independent slice
  with its own PR, its own tests, and a measurable coverage jump — never a big-bang batch.

## Root cause recap (measured)
`board_backfill.run()` iterates `boards_dir/"espressif"` only; every other brand dir is appended to
`needs_doc_url` and never touched. Espressif boards are ~complete (15–17/17 across the four fields);
all 73 non-Espressif boards are at 0. `io.gpio_pins` (the trend's `pinout`) is a special case — it
is NOT in `BACKFILL_FIELDS` even for Espressif (it arrives via new-board authoring), so it needs its
own treatment (§ Pinout, below), separate from the vendor rollout.

## The generalization: a per-vendor doc-URL resolver
v1 hardcodes one base (`USER_GUIDE_BASE = docs.espressif.com/...`). v2 introduces a **resolver
registry**: `VENDOR_DOC_RESOLVERS: dict[brand -> Callable[[board_id, frontmatter] -> list[url]]]`.

- Each resolver returns the **candidate official doc/product URLs** for a board on that vendor's own
  domain (ordered best-first). Espressif's existing logic becomes the `"espressif"` resolver —
  behaviour-preserving refactor, no output change.
- The **field extractors are reused unchanged** where they generalize (`extract_download_mode`,
  `extract_usb_serial`, `extract_getting_started`, `extract_images`). They operate on fetched raw
  text/HTML with vendor-neutral heuristics (sentence scan, `_BRIDGE_TOKENS`, `_IMG_SRC`); a field
  that the heuristic can't ground on a given vendor's page is simply omitted (cite-or-omit).
- `run()` iterates **every** brand dir that has a registered resolver (not just `espressif`); brands
  with no resolver yet fall through to `needs_doc_url` exactly as today (no regression, visible TODO).

This keeps the risky, vendor-specific part (URL shape + page structure) isolated to a small resolver
function per vendor, while the extraction/citation core stays single-sourced and tested once.

## Slice order (one PR each; stop-and-verify between)
1. **Refactor to the resolver registry** — extract Espressif into a resolver, prove byte-identical
   output on the 17 Espressif boards (golden test), no coverage change. Pure structural PR.
2. **m5stack (13 boards)** — first non-Espressif vendor. Chosen first: largest non-Espressif brand,
   structured docs at `docs.m5stack.com`, and it is the operator's own hardware ecosystem (highest
   verifiability — the extracted facts can be checked against physical boards). Target fields:
   `download_mode`, `usb_serial`, `getting_started`, `images`. The exact `docs.m5stack.com` URL
   pattern is confirmed by a live fetch during the build, not guessed.
3. **Subsequent vendors** — adafruit (11), lilygo (10), then the long tail — each its own slice,
   ordered by board count × doc-structure regularity. Re-evaluate after each: a vendor whose docs
   are not machine-extractable is flagged and **skipped explicitly** (logged, never silently), not
   forced.
5. **heltec (5 boards)** — `heltec_doc_candidates` on `docs.heltec.org`. UNLIKE the
   m5stack/adafruit/lilygo per-board maps, heltec's doc URL is a clean **deterministic rule**
   (verified live 2026-09-11 to yield all 5 real doc pages, 200, each describing the correct
   V3/ESP32-S3 board): strip the `heltec-` prefix, strip a trailing `-v3`, replace `-`→`_`, then
   `https://docs.heltec.org/en/node/esp32/<that>/index.html`. All 5 ids fit the rule exactly, so
   none is hardcoded (a future non-fitting board would go in a small verified override map, never
   forced onto the rule); the resolver only claims `heltec-`-prefixed ids (else `[]` → skipped
   doc-unreachable, never a guessed URL). **Grounds:** `getting_started` for all 5 (the resolved
   200 doc page IS the link); `usb_serial` only where the page NAMES the bridge — wifi-kit-32-v3
   and wifi-lora-32-v3 state "Integrated CP2102 … serial port chip" → `cp2102` (in the real data
   these are already filled, so a real run adds only `getting_started`). **Omitted:** `usb_serial`
   on wireless-stick-v3 / wireless-tracker / wireless-paper (their doc pages name no bridge — the
   only "Bridge"/"Boot" tokens are site-nav chrome, which must NOT false-positive the extractor);
   `download_mode` on all 5 (no Boot+Reset "Firmware Download mode" sentence); `images` on all 5
   (no og:image, and no dedicated heltec image extractor this slice). Honest per-board delta on a
   real run: 0→1 (`getting_started`), with `download_mode` + `images` explicitly omitted.
6. **seeed (3 boards)** — `seeed_doc_candidates` on `wiki.seeedstudio.com`, covering the 3 Seeed
   XIAO ESP32 boards (`xiao-esp32c3`, `xiao-esp32c6`, `xiao-esp32s3`). UNLIKE heltec's clean
   deterministic rule, the Seeed wiki slugs are **not case-uniform**: the C3 page is CamelCase
   (`XIAO_ESP32C3_Getting_Started`) while the C6/S3 pages are lowercase
   (`xiao_esp32c6_getting_started`) — a single naive rule can't yield all three. So, like the
   m5stack/adafruit/lilygo maps, this is a small **explicit per-board map** of the 3 URLs each
   fetched & verified 200 on 2026-09-11 (each page's main content describes the matching chip; the
   HTML is saved as the Slice-6 fixtures). Only confirmed URLs are ever emitted — never a guessed
   case variant; the resolver claims only the 3 mapped XIAO ids (else `[]` → skipped
   doc-unreachable, never a guessed URL). **Grounds:** `getting_started` for all 3 (the resolved
   200 wiki page IS the link). **Omitted:** `usb_serial` on all 3 (the getting-started pages name
   no USB-UART bridge in a form the extractor grounds), `download_mode` on all 3 (no Boot+Reset
   "Firmware Download mode" sentence), `images` on all 3 (no groundable og:image/filename, and no
   dedicated seeed image extractor this slice). Honest per-board delta on a real run: 0→1
   (`getting_started`), with `usb_serial` + `download_mode` + `images` explicitly omitted.
7. **lolin / wemos (6 boards)** — `lolin_doc_candidates` on `www.wemos.cc`, covering the 6 LOLIN
   (wemos) boards (`lolin-c3-mini`, `lolin-d32`, `lolin-d32-pro`, `lolin-s2-mini`, `lolin-s3`,
   `lolin-s3-mini`). LIKE heltec, lolin's doc URL is a clean **deterministic rule** (verified live
   2026-09-11 to yield all 6 real doc pages, 200, each describing the correct chip): strip the
   `lolin-` prefix, replace `-`→`_` → `<name>`; the family folder is `<name>` up to the first `_`
   (`c3_mini`→`c3`, `d32_pro`→`d32`, `s2_mini`→`s2`, `s3`→`s3`); then
   `https://www.wemos.cc/en/latest/<family>/<name>.html`. All 6 ids fit the rule exactly, so none
   is hardcoded (a future non-fitting board would go in a small verified override map, never forced
   onto the rule); the resolver only claims `lolin-`-prefixed ids (else `[]` → skipped
   doc-unreachable, never a guessed URL); the HTML is saved as the Slice-7 fixtures. **Grounds:**
   `getting_started` for all 6 (the resolved 200 doc page IS the link); `usb_serial` only where the
   page NAMES the bridge — d32 and d32-pro both state "CH340" → `ch340` (in the real data these two
   are already filled `ch340`, and s3-mini `native-usb-serial-jtag`, so a real run never rewrites
   them and adds only `getting_started`). **Omitted:** `usb_serial` on c3-mini / s2-mini / s3 /
   s3-mini (their doc pages name no bridge — must NOT false-positive the extractor);
   `download_mode` on all 6 (no Boot+Reset "Firmware Download mode" sentence); `images` on all 6
   (no groundable og:image/filename, and no dedicated lolin image extractor this slice). Honest
   per-board delta on a real run: 0→1 (`getting_started`), with `download_mode` + `images` (and
   `usb_serial` where the page names no bridge) explicitly omitted.

8. **unexpected-maker (4 boards)** — `unexpected_maker_doc_candidates` on `esp32s3.com`, covering
   the 4 Unexpected Maker boards (`um-tinys3`, `um-pros3`, `um-nanos3`, `um-feathers3`). LIKE
   heltec / lolin, a clean **deterministic rule** (verified live 2026-09-11, all 4 return 200 and
   each describes the correct ESP32-S3 board with a USB-C connector): strip the `um-` prefix →
   `<name>`, then `https://esp32s3.com/<name>.html`. All 4 ids fit the rule exactly, so none is
   hardcoded; the resolver only claims `um-`-prefixed ids (else `[]` → skipped doc-unreachable,
   never a guessed URL); the frontmatter `brand` is exactly `unexpected-maker`, so it registers
   under that key; the HTML is saved as the Slice-8 fixtures. **Grounds:** `getting_started` for
   all 4 (the resolved 200 doc page IS the link); `usb_serial` for all 4 (each page states
   "Native USB + USB Serial JTAG" → `native-usb-serial-jtag`). **Omitted:** `download_mode` on all
   4 (no Boot+Reset "Firmware Download mode" sentence). **`images` is GATED OFF for the vendor**
   (added to `VENDOR_UNGROUNDABLE_FIELDS`): the espressif filename image heuristic mis-grounds a
   cross-board pinout graphic on `um-nanos3`, so images must never auto-ground for these pages
   until a dedicated UM image extractor exists (cite-or-omit, never a wrong image). Honest
   per-board delta on a real run: 0→2 (`getting_started` + `usb_serial`).

9. **dfrobot (6 boards)** — `dfrobot_doc_candidates` on `wiki.dfrobot.com`, covering the 6 DFRobot
   ESP32 boards (`beetle-esp32-c3`, `beetle-esp32-c6`, `firebeetle-2-esp32-c6`,
   `firebeetle-2-esp32-e`, `firebeetle-2-esp32-s3`, `firebeetle-esp32`). Each board's official wiki
   page is `wiki.dfrobot.com/dfrXXXX`, where `dfrXXXX` is the product SKU. UNLIKE heltec/lolin's
   deterministic rule, the **SKU is NOT derivable** from the board id (beetle-esp32-c3 → dfr0868,
   beetle-esp32-c6 → dfr1117 — adjacent boards, non-adjacent SKUs), so — like the seeed
   `SEEED_DOC_URLS` map — this is a small **explicit per-board map** (`DFROBOT_DOC_URLS`) of the 6
   URLs each fetched & verified 200 (no redirect) on 2026-09-11, with each page's `<title>`
   content-matched to OUR board record (dfr0975 is the S3 **N16R8** 16MB/8MB-PSRAM variant, NOT
   dfr1145 the N4 4MB variant; dfr0478 is the **original** FireBeetle ESP32, not a "FireBeetle 2").
   Only confirmed URLs are ever emitted — never an invented/guessed SKU; the resolver claims only
   the 6 mapped ids (else `[]` → skipped doc-unreachable, never a guessed URL); the frontmatter
   `brand` is exactly `dfrobot`, so it registers under that key; the HTML is saved as the Slice-9
   fixtures. **Grounds:** `getting_started` for all 6 (the resolved 200 wiki page IS the link);
   `usb_serial` = `ch340` only where the page NAMES the bridge in product prose — firebeetle-2-esp32-e
   ("uses the CH340 serial chip") and firebeetle-esp32 ("installing the CH340 driver … for
   FireBeetle ESP32"); the latter is already filled `ch340` in the real data, so a real run adds only
   `getting_started` for it. **Omitted:** `usb_serial` on beetle-c3 / beetle-c6 / firebeetle-2-c6 /
   firebeetle-2-s3 — their pages name no bridge in a groundable form (the pinout table labels a JTAG
   *debug pin*, not the USB-Serial-JTAG flashing peripheral, which must NOT false-positive the
   extractor); `download_mode` on all 6 (no Boot+Reset "Firmware Download mode" sentence); `images`
   on all 6 (the default filename heuristic finds nothing on any of the 6 — **no image gate needed**,
   unlike lilygo/unexpected-maker). Honest per-board delta on a real run: 0→1 (`getting_started`),
   or 0→2 (`getting_started` + `usb_serial`) for firebeetle-2-esp32-e.

10. **sparkfun (5 boards)** — `sparkfun_doc_candidates` on `learn.sparkfun.com`, covering the 5
   SparkFun ESP32 boards (`sparkfun-esp32-thing`, `sparkfun-thing-plus-esp32-wroom`,
   `sparkfun-micromod-esp32-processor`, `sparkfun-thing-plus-esp32-s2-wroom`,
   `sparkfun-iot-redboard-esp32`). Each board's official page is a `learn.sparkfun.com/tutorials/<slug>`
   hookup guide. UNLIKE heltec/lolin's deterministic rule, the **slug is NOT derivable** from the
   board id (sparkfun-esp32-thing → esp32-thing-hookup-guide, but sparkfun-thing-plus-esp32-s2-wroom →
   esp32-s2-thing-plus-hookup-guide — the words reorder and the `-wroom` suffix drops), so — like the
   seeed/dfrobot maps — this is a small **explicit per-board map** (`SPARKFUN_DOC_URLS`) of the 5 URLs
   each fetched & verified 200 (content-matched to OUR board record; their HTML is the Slice-10
   fixtures). Only confirmed URLs are ever emitted — never a guessed slug; the resolver claims only
   the 5 mapped ids (else `[]` → skipped doc-unreachable, never a guessed URL); the frontmatter
   `brand` is exactly `sparkfun`, so it registers under that key. **Grounds:** `getting_started` for
   all 5 (the resolved 200 hookup-guide page IS the link); `usb_serial` = `ch340` only where the page
   NAMES the bridge in product prose — iot-redboard-esp32 (in the real data thing-plus-esp32-wroom is
   already filled `ch340`, so a real run never rewrites it); `download_mode` = `auto` only on
   thing-plus-esp32-wroom, whose page states in prose that the board carries an "auto-reset circuit"
   bound to serial upload — a citeable auto claim. **Omitted:** `usb_serial` on esp32-thing / micromod
   / s2-wroom (native, name no bridge) and on thing-plus-esp32-wroom (its page names only the USB-C
   *connector*, not a bridge chip enum — must NOT false-positive the flash-critical extractor);
   `download_mode` on the other four (no Boot+Reset sequence and no auto-reset claim); `images` on all
   5 (the default filename heuristic finds nothing — **no image gate needed**, unlike
   lilygo/unexpected-maker). Honest per-board delta on a real run: 0→1 (`getting_started`), or 0→2
   (`getting_started` + `usb_serial` for iot-redboard, or `getting_started` + `download_mode` for
   thing-plus-esp32-wroom).

11. **freenove (3 boards)** — `freenove_doc_candidates` on `docs.freenove.com`, covering the 3
   Freenove ESP32-S3 Display boards (`freenove-fnk0104a`, `freenove-fnk0104b`, `freenove-fnk0104s` —
   the 2.8" ILI9341 NonTouch, 2.8" ILI9341 Touch and 4.0" ST7789 Touch variants of the FNK0104
   line). UNLIKE every prior slice, **all 3 variants share ONE official family doc** —
   `https://docs.freenove.com/projects/fnk0104/en/latest/` — CONFIRMED live=200 on 2026-09-11; the
   **per-variant slugs (`fnk0104a`/`b`/`s`) each return 404**, so only the base `fnk0104` doc exists
   and it is the ESP32-S3 Display family doc that covers all three hardware variants. So — like the
   seeed/dfrobot/sparkfun maps — this is a small **explicit per-board map** (`FREENOVE_DOC_URLS`),
   all three ids pointing at the ONE verified family-doc URL (its HTML, identical for all 3 since
   they cite the same source, is saved as the Slice-11 fixtures). Only the confirmed 200 URL is ever
   emitted — never a guessed per-variant slug; the resolver claims only the 3 mapped ids (else `[]` →
   skipped doc-unreachable, never a guessed URL); the frontmatter `brand` is exactly `freenove`, so
   it registers under that key. **Grounds:** `getting_started` for all 3 (the resolved 200 family-doc
   page IS the link). **Omitted:** `usb_serial` on all 3 (the fnk0104 landing page is a Sphinx
   toctree index naming no bridge chip in a groundable form — a "USB_Serial" project title is not a
   chip enum — must NOT false-positive the flash-critical extractor); `download_mode` on all 3 (no
   Boot+Reset "Firmware Download mode" sentence); `images` on all 3 (the default filename heuristic
   finds nothing — **no image gate needed**, unlike lilygo/unexpected-maker). Honest per-board delta
   on a real run: 0→1 (`getting_started`), with `usb_serial` + `download_mode` + `images` explicitly
   omitted.

12. **elecrow (1 board)** — `elecrow_doc_candidates` on `www.elecrow.com/wiki`, covering the 1
   Elecrow CrowPanel board (`elecrow-crowpanel-esp32-s3-579-epaper`). The wiki article slug is NOT
   derivable from the board id (→ `CrowPanel_ESP32_E-paper_5.79-inch_HMI_Display` — the "579" becomes
   "5.79-inch", "epaper" becomes "E-paper", and "HMI Display" is added), so — like the
   seeed/dfrobot/sparkfun/freenove maps — this is a small **explicit per-board map**
   (`ELECROW_DOC_URLS`), the single URL CONFIRMED live=200 on 2026-09-11 (content-matched to OUR
   board record; its HTML is the Slice-12 fixture). Only the confirmed 200 URL is ever emitted —
   never a guessed slug; the resolver claims only the mapped id (else `[]` → skipped doc-unreachable);
   the frontmatter `brand` is exactly `elecrow`, so it registers under that key. **Grounds:**
   `getting_started` (the resolved 200 page IS the link); `images` = a PINOUT — the page embeds one
   `…-pinout.webp` under **this board's own** asset folder, so the default espressif filename
   heuristic grounds it high-confidence-or-omit (this board's own diagram, never a cross-board one).
   **Omitted:** `usb_serial` (the page names only a "Type-C Interface … for program flashing", not a
   bridge chip enum — must NOT false-positive the flash-critical extractor); `download_mode` (no
   groundable Boot+Reset download-mode sentence). Honest per-board delta on a real run: 0→2
   (`getting_started` + `images`).

13. **waveshare (2 boards)** — `waveshare_doc_candidates` on `docs.waveshare.com`, covering the 2
   Waveshare ESP32-S3 boards (`waveshare-esp32-s3-rlcd-42`, `waveshare-esp32-s3-touch-lcd-349`). The
   wiki article slug is NOT derivable from the board id (→ `ESP32-S3-RLCD-4.2` /
   `ESP32-S3-Touch-LCD-3.49` — the "42"/"349" decimal dots come back and the casing/hyphenation is
   fixed), so — like the seeed/dfrobot/sparkfun/freenove maps — this is a small **explicit per-board
   map** (`WAVESHARE_DOC_URLS`), only URLs CONFIRMED live=200 on 2026-09-11 (content-matched to OUR
   board records; their HTML is the Slice-13 fixtures). Only confirmed 200 URLs are ever emitted —
   never a guessed slug; the resolver claims only the 2 mapped ids (else `[]` → skipped
   doc-unreachable); the frontmatter `brand` is exactly `waveshare`, so it registers under that key.
   **Grounds:** `getting_started` for both (the resolved 200 page IS the link). **Omitted:**
   `usb_serial` on both (the pages name only a "Type-C Interface … for program flashing", not a
   bridge chip enum); `images` on both (the default filename heuristic finds nothing — **no image
   gate needed**); `download_mode` on both — **GATED OFF via `VENDOR_UNGROUNDABLE_FIELDS`**: the
   docs.waveshare.com wiki flattens its hardware description into a big PERIODLESS table/list, so
   `_visible_text` yields the WHOLE PAGE as one "sentence" containing boot/reset/"download mode" and
   `extract_download_mode`'s manual branch swallows the **whole-page blob** as `steps` (a >1000-char
   fragment) — a structural false-positive on a flash-critical field (the lilygo/unexpected-maker
   trap at page-structure scale). Notably RLCD-4.2's real instruction is even Boot-ONLY ("hold BOOT
   to power on again to enter download mode", no Reset), so it isn't the standard Boot+Reset manual
   sequence anyway. Writing that blob would be worse than omitting → gated OFF, honestly OMITTED.
   Honest per-board delta on a real run: 0→1 (`getting_started`). **This slice closes the
   source-discovery campaign — 13 vendors registered.**

## Pinout (`io.gpio_pins`) — deferred, separate track
The trend's `pinout` is the `io.gpio_pins` **array** (raw exposed GPIO numbers), the hardest field:
it needs a machine-readable pin table, not prose or a URL. It is out of scope for the vendor
rollout above and gets its own spec after ≥1 vendor slice lands, because its extraction problem is
orthogonal to doc-URL resolution. (Note: `images.pinout` — the diagram *URL* — is easy and rides
`extract_images` in the vendor slices; do not conflate it with `io.gpio_pins`.)

## Guarantees / non-negotiables
- **REPORT-driven, deterministic.** No clock in core; same board + same fetched page ⇒ same output.
- **Cite-or-omit preserved.** Every written field carries its source; unfetchable ⇒ omitted, board
  left unchanged (never a partial/invented write).
- **No Espressif regression.** Slice 1 is guarded by a golden test over the 17 Espressif boards.
- **Network at the edges only.** Fetching stays behind the same injection seam v1 uses, so the
  extraction/resolver logic is unit-tested offline with fixture pages (realistic vendor HTML, never
  synthetic lorem).
- **File ceiling.** If `board_backfill.py` approaches ~900 lines, split resolvers into
  `jr/board_resolvers.py`; keep extraction and orchestration separable.

## Amendment 2026-12-16: `platformio_definitions` joins the backfill gate

Owner, 2026-12-16 ("fix all"): the board → PlatformIO definition link is a gated field, written by a machine and
re-derived by the trusted `claims` check like any other. Measured that day: the deterministic linker
(`jr/platformio_link.py`, R1/R2 evidence, every ambiguity refused) links 57 boards. 21 of them have no definitions,
because nothing ran it after 2026-11-22: 17 had their evidence since August or September, and 4 gained it from
backfill citations after 2026-12-10. 11 of those 21 have no firmware recipe, and a build-target fact reaches a board
only through its cited definitions.

- **The gate:** `jr/gated_fields.json` lists `platformio_definitions`. `check_board_backfill` re-derives an added
  `platformio_definitions` with `platformio_link.derive` on main's catalog, so the evidence is main's records and
  never the PR's. The values must be equal, and the field's new citations must be exactly the manifest files the
  linker cites, in order: one per lineage, as `write_definitions` writes them. Only an addition passes; a changed
  field is a changed field.
- **The source:** each lineage's release tarball at its pinned tag (official v8.0.0, pioarduino 61.04.00), one
  request per lineage, with its sha256 printed. Measured 2026-12-16: the tarballs hold 314 and 305 board manifests,
  and each file's sha256 equals all 78 recorded `manifest_digest` values. A tarball that cannot be read whole is
  INCONCLUSIVE, never a partial set.
- **[REAL] on main's catalog:** each of the 21 boards, linked by `write_definitions` and then kept by the publisher's
  `gated_only`, PASSes the real check. The plan through the tarballs equals the plan through the per-file API: 376
  definitions, 57 linked, 4 refused.
- **The order:** CI runs this check from the `jr-trusted` tag, so the producer (the hourly backfill stage writing
  the field) lands only after the tag holds this gate. Before then, a backfill PR that adds the field fails as
  ungated and would hold every other field in it.

## Success signal (how we know it worked)
After the m5stack slice, `data-trend.jsonl` (v2 `entity_fields`) shows `boards.getting_started`,
`boards.images`, `boards.download_mode`, `boards.usb_serial` counts rise by the number of m5stack
boards whose docs yielded each field — and the per-field **momentum** verdict flips from `flat` to
`improving`. That is the measurement loop (SPEC-data-trend v2) closing on a real fix.
