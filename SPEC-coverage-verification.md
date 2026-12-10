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
