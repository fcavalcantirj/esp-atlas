# SPEC — Firmware coverage → real-world verification (no hand-curation)

> `test_every_firmware_has_a_run_case` requires a **hand-authored** coverage-matrix case per
> firmware. Fine for a few curated ones; **impossible** now that Jr adds 40+ autonomously — it
> reds CI on every batch. Kill the hand-curation gate; replace "coverage" with truth from *usage*.
> (Felipe, 2026-09-02: "a new matrix asking for hand curation? impossible. I tried the firmware
> on board, didn't work — we need a space to check this.")

## Phase 1 — kill hand-curation, add the verification space (CI green tonight)

### Remove the per-firmware hand-case gate
- **Delete** `test_every_firmware_has_a_run_case` (the "every seeded firmware needs a RUN_MATRIX
  case" assertion).
- **Keep** the curated `RUN_MATRIX` as a *characterization* subset (diverse firmware kinds) — it
  no longer has to cover every firmware; `test_run_matrix_firmware_ids_are_real` stays.
- **No auto "it works" assertion** — code can't know if firmware actually runs on hardware.

### The verification space lives on the RECIPE
A recipe **is** a firmware×board pairing, so "did it work" is a fact about that pairing:
`data/recipes/<board>__<firmware>/recipe.md` frontmatter:
```yaml
tested:
  status: works | broken | untested     # default: untested when absent
  via: website-flash | physical | report
  as_of: YYYY-MM-DD
  note: "e.g. README claims C5 support; real flash bricked / no boot / worked fine"
```
- Optional in `schema/recipe.schema.json` (absent ⇒ untested).
- **User-visible** — the flash panel renders ✓ verified-working / ⚠ reported-broken.
- **Self-writing** — the website flash flow and physical tries write it (the First-Flash loop
  feeds it; e.g. the C5 J5-jumper find is a `broken`+note).

### The replacement test (loud gaps, zero hand-curation)
- A recipe may be `status: broken` **only with a `note`** (a broken combo must say why — the gap
  stays loud, ROADMAP-style, never papered over).
- New firmware **never** needs a hand case. That's the whole win.

## Phase 1b — verification is PERISHABLE and dated (the `as_of` heartbeat)

> Felipe, 2026-09-02: "if someone flashes successfully via website, will it update the timestamp?
> it should, always, right? because it can also stop working."

Yes — always. `known-good` is really **known-good *as of* a date**, exactly like the popularity
`as_of` snapshot. A recipe that flashes today can regress when the firmware ships a new release,
a new silicon revision arrives (the C5 rev-v1.2 story), or the browser flasher changes. So the
recipe's `verified_at` is a **freshness heartbeat**, not a one-time stamp:

- **Every successful flash → refresh `verified_at` to today.** Confirms "still works as of today."
  Fresh verification outranks stale; a `known-good` last confirmed months ago is a soft gap that
  surfaces on a **re-verify worklist** (same shape as the popularity-refresh job).
- **A failed flash of a recipe that claims it works → records a dated failure signal**, which can
  flip `status` toward `broken` **with a `note`** (guarded by `test_no_broken_recipe_without_a_reason`).
  That is the "space to mark the one that didn't work."

**Mechanics (the honest constraint).** The website runs on Vercel serverless — read-only FS, it
**cannot** commit to git, so it must never rewrite catalog truth directly. The loop:
1. The flash flow emits a **dated flash-result event** (success/failure + chip rev + firmware
   version + esptool-js/browser), cited by that event.
2. **Jr** (the bot, which has repo write in CI/cron) aggregates events → opens a **PR** bumping
   `verified_at` / `status` / `notes`. Human merges (JR Law 3 — bot proposes, human disposes).

Everything stays git-tracked and cited; the citation for a website verification is the flash
event itself. Build order: the Jr-side write-back (data + PR) is normal latitude; the website
**emit** touches `apps/web` and ships only with Felipe's explicit OK.

## Phase 2 — routing precision (fixes the wifi6 hijack + the unroutable 3)
Intent routing = deterministic firmware **name-match** OR LLM→**allowlisted filters**. The
name-match is imprecise both directions:
- **Too greedy:** "a wifi 6 board" matches a firmware whose *name* contains "wifi" → hijacks the
  `radio: wifi-6` filter. **Fix:** a **capability vocabulary** (wifi-6, wifi, lora, zigbee, ble,
  thread, matter, mesh, sub-ghz, 5ghz, ethernet…) present in a query **forces the filter path**, never
  overridable by a firmware-name match.
- **Too weak:** `m5gotchi` / `meowusb-ble` / `space-clock` don't route to their own names.
  **Fix:** tighten name-matching so a firmware's distinctive name routes to *it*, without generic
  tokens leaking.
- **Generic name words (2026-11-15, derived, no hand list):** a single word of a firmware's name
  routes on its own only if it is not common English (Zipf >= 3.6 in the vendored, generated
  `apps/core/src/esp_atlas_core/common_words_en.txt`, see `scripts/gen_common_words.py`) and not
  hardware vocabulary (a word of any catalogued board, module, chip or brand id or name). The full
  name and id always route, and so does the name's lead pair of words (leading capability words
  skipped, no hardware word in it): "run evil portal" and "run bit-pirate" route, while a later pair
  ("ai assistant", "ssh client") and a lone common word never do. Misses are preferred to hijacks:
  "army knife" falls to the LLM path, and "cardputer" no longer lands on an unrelated firmware.

## Order (Felipe: coverage first)
1. **Phase 1** — remove the gate + recipe `tested` field + replacement test → **CI green**.
2. **Phase 2** — routing precision → resolves the wifi6 hijack + the 3 unroutable names.

## Amendment 2026-11-30: the hardware lab's `tested` (supersedes the sketch above)

The sketch above (`works|broken|untested`, `via: website-flash|physical|report`) never entered the schema. The first
writer of `tested` is the hardware lab (`jr/lab/`, docs/handovers/2026-11-30-jr-hardware-lab). Its shape is the one
in `schema/recipe.schema.json`:
- `status` is `boots | broken`. **`boots` means it booted, never "works"**, and the lab never writes `works`.
- `via` is `lab`.
- The fields are `as_of`, `version`, `asset_url`, `sha256`, `offset`, `board_serial`, `log_url` (a raw URL at a
  40-hex commit sha in this repository: the immutable capture), `capture_seconds` and `resets`.

Rules:
- **Cite-or-omit.** `tested.asset_url` and `tested.log_url` each need a sources[] row whose url IS that value
  (`esp_atlas_core.validate`).
- **The recipe's `status` tier is never changed by `tested`.**
- **Re-check from trusted code.** Every `tested` that a PR adds or changes is re-checked by `scripts/check_lab.py`
  (human-only), from main's and the jr-trusted tag's code. It re-fetches the asset and re-hashes it, re-fetches the
  log and re-judges its capture, and checks the board serial against `jr/lab_boards.json`.
- **A fetch failure is INCONCLUSIVE, never a verdict.**
- **What a lab PR may change.** A `jr/lab-*` PR (kind `lab`, switch `lab_automerge`, kill `JR_LAB`) may change only:
  - `tested`;
  - `flash` (adding a release-bin rail equal to the tested asset) **for a `boots` result only**. **A `broken` result
    never publishes a flash path (2026-12-10):** the site blocks installs on the recipe's `status` alone
    (`apps/web/lib/flash-rail.ts`, `esp_atlas_core.flash.bin_url_for`), so a rail beside `tested.status: broken` was an
    install button for an image the lab watched boot-loop (#2389, #2392, 24 resets each). The writer adds no rail for
    `broken`; `broken` on a recipe that already carries this rail is a named refusal (`RailConflict`, the item is
    parked, a person decides: the lab never retracts a rail a person put there); and `scripts/check_lab.py` FAILs any
    broken head that carries `flash.bin_url`, whoever put it there. The recipe's `status` is still never changed.
  - appended sources[] rows for those fields;
  - `verified_at`;
  - files under `docs/lab/`.
- **`broken` needs more.** It requires the parking image to boot before and after, and a second flash that
  reproduces the failure.

## Amendment 2026-12-14: Launcher apps

A release whose only image for the board's chip is an app image is what M5Stack Launcher-style app stores install: the
app alone, written into the Launcher's app partition. Measured 2026-12-14: 12 of the Cardputer-ADV's 39 recipes are
refused `app_only` for that reason. This section says how the lab tests them without stranding its bench. The spike
(LEDGER 095, GLIDE 4.0 on the Cardputer-ADV) is where the numbers below come from.

- **When a release counts as a Launcher app.** Its only image for the chip is an app image (the feeder's `app_only`:
  0xE9 and the chip id at 0x0, no partition table at 0x8000). It is testable only on a board whose `jr/lab_boards.json`
  entry opts in with `compose_apps: true`. That file is human-only: the opt-in is a person's consent to the strand risk
  on that board. An entry that opts in must list `touch_1200` in its reset ladder (the recovery below), or it is refused.
  On a board that does not opt in, the release is refused `app_only`, as before.
- **How the lab tests it.**
  - The lab composes `parking[0:slot] + app`. The slot is the start of the parking image's single app partition, read
    from its partition table at 0x8000. The feeder reads it with a range request on the parking image; the lab and the
    re-check read it again from the parking bytes. The app must fit that partition's size.
  - The composed bytes must pass the same `esp_image.validate_merged` as a merged release, with the first app at the
    slot. The lab flashes them at 0x0.
  - The queue holds composed items (`compose: "parking"`, `offset` = the slot, `sha256` = the app's digest) after every
    merged item. A feed that cannot read the slot refuses the release `parking_unreadable`; a parking table without
    exactly one app partition refuses it `no_parking_slot`. Both are retried at the next feed.
- **What `tested` records.**
  - `offset` is the slot (`0x10000` for Launcher 2.8.0); `asset_url` and `sha256` are the app's.
  - `installed_with: {url, sha256}` is the parking image. It needs a sources[] row `tested.installed_with.url` whose url
    IS that value (cite-or-omit, `esp_atlas_core.validate`).
  - The log names the composition and the composed sha256.
  - `resets` is the serial capture's `rst:` count, or the USB re-enumeration count when the USB rule below decides.
  - The API's `RecipeTested` model carries `installed_with` (optional, `None` for a merged result), so the record and
    its response say the same thing.
  - The site shows no lab badge for a composed result: the badge's copy is the owner's, and it names the lab's own
    serial capture, which may not be what decided a composed `boots`.
- **No flash rail, ever, for a composed result.** The site's installer writes one image at one offset, so it cannot
  install the composition, and the app alone at the slot is not what the lab tested. The writer adds no rail. A recipe
  that already carries `flash.bin_url` or `flash.parts` is a named refusal (`RailConflict`). `scripts/check_lab.py`
  FAILs any composed `tested` whose recipe carries one.
- **The re-check.** `check_lab.py`:
  - checks that `installed_with` is the parking image listed for that board, and that the board opts in;
  - re-fetches both files and checks each hash;
  - re-composes and re-validates, and checks that the slot is `tested.offset`;
  - re-hashes the composition against the log's composed sha256;
  - then re-judges the log.
- **Boot by the app's own USB device.** An app that takes the USB port over prints nothing on the lab's serial port. In
  the spike, GLIDE gave 0 chars and showed up as its own device, 303a:474c "Atomic Creations GLIDE", with the board's
  serial. For a composed item, when the serial capture alone is inconclusive and shows no panic, the USB rule decides:
  - **`boots`:** the log's USB lines show the board's USB serial back under a new descriptor (a vid:pid other than the
    one before the flash) within 10 s of the flash (counted from when esptool returned, not from when the capture
    began). From then on it stays enumerated for the whole window, with
    0 disconnects.
  - **`broken_signal`:** at least `LOOP_RESETS` re-enumerations in the window. `broken` then needs the same
    reproduction as any item.
  - **`inconclusive`:** anything else.

  Its meaning is unchanged: `boots` means booted, never "works".
- **The USB lines.** `jr/lab/run.py` writes them in the log header, for composed items only, before the first capture.
  `jr/lab/verdict.py` reads them from the log alone, in run.py and in the re-check alike:

      # composed parking <url> sha256 <hex> slot 0x<hex> size 0x<hex> composed_sha256 <hex>
      # usb before <vid>:<pid> devnum <n>            (or: # usb before absent)
      # usb samples <N> every <s>s for <window>s
      # usb t=<seconds> <vid>:<pid> devnum <n>        (or: # usb t=<seconds> absent), exactly N lines

  - **Which device.** It is the one whose sysfs `serial`, hex digits only, equals the board's serial, hex digits only:
    the USB-Serial/JTAG spells it with colons and an app without. The sysfs root is `JR_LAB_USB_DIR` (default
    `/sys/bus/usb/devices`), so fakes can stand in for it.
  - **Re-enumerations and disconnects.** A sample present after an absent one, or at another `devnum` than the sample
    before it, is a re-enumeration. An absent sample, or a `devnum` change, is a disconnect.
  - **Why it is unforgeable.** The first block in the log is the one read, and its line count is declared, so nothing
    the firmware prints can add a line to it.
  - **Stamps.** A sample is stamped once its read is done and written rounded up to the millisecond, so no stamp is
    earlier than what it saw and rounding never brings a sighting inside the 10 s deadline.
- **Recovery.** The reset-ladder rung `touch_1200` is aimed at the board's USB serial, not at its by-id name:
  1. The lab opens the port that carries the serial now (the app's own CDC port after a takeover) at 1200 baud with DTR
     and RTS released, then closes it. A protocol error while the board resets mid-call counts as the touch.
  2. The board comes back in ROM download mode under its by-id name (in the spike, within 4 s).
  3. The parking image is flashed.

  Before parking is restored, a board whose by-id port is gone walks its ladder first.
- **One strand per image, never a loop.** An item after which parking could not be restored is parked at once and named
  in the strand reason. Without that, `PARK_AFTER` would run it twice. The image is the board and the app's sha256,
  whatever recipe names those bytes.
- **The board restores itself after the person's step.** A board stranded with that reason ("left the board without
  its parking image") has its parking image written back by the stranded canary: the reset ladder, the flash, the
  capture. The canary does this only after the backup and parking-image checks pass, then judges the canary as usual.
  It flashes at most once an hour per board (`restore_tried` in the runner's state, stamped when the restore is
  tried, renewed as the parking flash starts and once it returns, and rounded up to the second, so the hour counts
  from the last write), which bounds flash wear at a 15-minute pass. A board stranded for any other reason keeps the reset-and-capture
  canary and is never flashed by it.
- **Residue, stated plainly.** An app that disables the USB-Serial/JTAG and ignores the touch needs a person. Espressif
  says download mode then needs GPIO0 low plus a reset. The Cardputer-ADV brings out neither G0 nor EN on a header: power
  off, hold G0, connect. The nudge for that strand says: "hold G0 while plugging the board in; the lab writes its
  parking image back within the hour; if the board is not back then, unplug it and plug it in once more". The second
  replug is there because, per Espressif's esptool docs on `--after`, the USB-Serial/JTAG takes RTS as a core reset that
  does not re-sample the strapping pins, so a chip put in download mode by hand may stay there after the flash
  ([advanced options](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/advanced-options.html)).
