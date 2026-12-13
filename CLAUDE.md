# CLAUDE.md — esp-atlas

## The motto — non-negotiable

> # 100% of esp-atlas info is verified and verifiable.

Every hard spec on this site is either **quoted** from an official source (the number
appears verbatim on a page you can open) or **derived** with the math shown and every
input cited. Nothing is asserted from a model's memory — ever. Two structural rules
enforce it:

- **Cite-or-omit.** A hard spec ships with a `sources[]` entry (`field` + live `url` +
  `verified` date) or it is **omitted**. Never guessed. (`price_tier` is the only
  editorial-exempt field.) `scripts/validate.py` + `check_sources_live.py` gate this in CI.
- **Derived ≠ quoted.** A computed value (e.g. `io.gpio_free`, `io.gpio_pins`) shows its
  derivation in `notes`, cites the pinout source AND the reserved-pins source, and is
  human-verifiable step by step. Verified against the source, not just plausible.

If you cannot verify a value against a real, current source, you do not have it. Omit it
and say so. A smaller true catalog beats a larger guessed one.

*(The `esp32-s31` lesson, in one line: a model claimed a real part didn't exist; the fix
was to make the official source the authority. That rule is now structural.)*

## The north star — what people search, and how (owner, 2026-12-04)

esp-atlas is a living catalog of ESP32: specifications, images, pins, what runs on what. **What people are
searching, and how, is the north star.** The loop, in the owner's words:

> **Site must be alive. Complete the info of what we have. Understand what and how people are searching.
> Align catalog and URL slugs towards it. Repeat.**

Curated: every record cited, every change measured. Atlas Jr runs the loop by itself; parts of the pipeline may be
recursive. Everything it needs exists (hermes, the Pi, the subscription, the API key, the internet). No step of the loop
requires an LLM; an LLM only writes code when a lane stalls, under a committed daily cap (API first, then the
subscription). **The judge is the data: Search Console (impressions, clicks) and GA4 (engaged sessions, flashes) must
keep increasing week over week; a week they do not is a week we did it wrong**, whatever else shipped. Below that, the
tripwire numbers (records a day, the scoreboard's consecutive ok days, impressions the shipped pages earn); never a new
layer. The pipeline itself: `docs/DARK-FACTORY.md`.

## The site is autonomous — every new board must work (owner, 2026-12-12)

> **We need the site to be autonomous. New boards will arrive. All must work. Find new boards, fill their specs,
> search for firmware, test on actual hardware, publish, repeat.** … **ALL MUST BE AUTONOMOUS.**

No step of that loop is a person. A step that cannot take a new board through without a hand is the bug: a field
no stage can write, a vendor with no resolver, a board no bench has run. Each is a gap measured by the gauge and fixed
as code, never by filling the record by hand. Measured state when this was written (main `009aa563`):

| Step | Who does it | Measured 2026-12-12 |
|---|---|---|
| Find new boards | daily demand executor (search and PAM classes, one new board a day) | 8 boards added Nov 12–Dec 12, the last on Nov 30; 123 in the catalog |
| Fill their specs | hourly backfill (deterministic extractors per vendor × field) | gauge 65.6 %, flat since Dec 7. Pinout 17 % has no writer at all (`SPEC-board-grounding.md` Phase 1 never shipped) |
| Search for firmware | hourly tick | 40 firmware added in 30 days; 194 in the catalog |
| Test on actual hardware | the lab (`docs/lab/`, `lab_automerge` on) | one board on the bench (m5cardputer-adv): 9 results (7 boot, 2 broken), 6 queued |
| Publish | machine merge, then deploy | Dec 12: 14 tick PRs merged by the machine, 8–14 min each |
| Repeat | the runner's hourly and daily timers | |

Where a person is still in the loop (measured 2026-12-12); each one is a gap to close in code:
- **The `jr-trusted` tag** (DEPLOY.md "Moving jr-trusted"): until 2026-12-13 only a person moved it, at most once a day; its
  closure holds every vendor extractor and `jr/board_backfill.py` (58 modules). A new extractor's values cannot pass
  `check_claims` until the tag moves: the Adafruit dimensions extractor merged Dec 7, its values reached main Dec 10.
  Since #2749 (once the tag holds it) a field the tag's resolver omits is re-derived by main's code, so a NEW extractor's
  values pass the same day; a fix to an extractor the tag already holds waits for the move. **The move is automatic
  since 2026-12-13 (#2765 turned `trusted_tag_automove` on in `jr/autonomy.json`):** the `trusted-tag` workflow
  (`scripts/trusted_tag.py`, human-only, run from the tag) moves it to a commit of main that soaked 24 h with a green
  validate run, when every commit that changed the gates' closure was the owner's merge, a machine merge with a trusted
  agent-review PASS at its exact head, or an admin's direct push (never a GitHub-made commit with no PR found);
  anything else refuses and waits for a person.
  `JR_TAG_AUTOMOVE=0` kills it, and the owner's account stays the manual fallback.
- **Human-only paths** (`scripts/code_canary.py` `HUMAN_ONLY`, 31 paths: the gates, switches, `jr/gated_fields.json`,
  providers, kinds): a change to one merges only by a person. Giving pinout a writer is one such change.
- **The bench**: a board reaches the lab only when someone plugs it in (`jr/lab_boards.json`, human-only).
- **An exhausted search, PAM or hygiene receipt** waited for a person's `settle` or `retry` until #2756 (2026-12-12):
  every class now settles its own. Left: a PR closed before it was linked on main.

**No cap on new boards (owner, 2026-12-12: "no cap.").** This replaces the "one a day; it is not widened" limit on the
demand executor authoring brand-new boards (2026-11-17 above); cite-or-omit, the quotes job and the guards still apply
to every board. The source of new boards is the official board registries (`data/board_universe.json`, built by
`scripts/build_board_universe.py` from arduino-esp32 and pioarduino): measured 2026-12-12, 740 entries live (706 when
pinned on Sep 7; 34 arrived since), 574 not in the catalog, all 219 pioarduino ones naming the vendor's product page.
What still bounds the rate is machine capacity: the coding lane's runs a day (`jr/providers.json`). Since #2752 the
`universe` demand class turns those entries into board work (no daily new-item cap, at most 3 live), and since #2753 the
demand canary has no daily merge cap. A dead citation is repaired the same way since #2754: `jr/source_run.py` lists a
url DEAD on two consecutive daily runs, one record fix a day, verified live at the merge (`catalog_source`).

## How to work here
- **Contributor mechanics** (data model, schema, validate, one-pass record authoring): see `AGENTS.md`.
- **Ownership map / vocabulary** (which spec owns what): see `SPEC-INDEX.md` — it wins on any conflict.
- **Roadmap / current delivery**: see `BIBLE-PLAN.md`.
- **North star:** answer *"will THIS board do MY project, and exactly how do I wire it?"* — verifiably.

## Git & GitHub
- `git push` over SSH already authenticates as the repo owner — no account flip needed.
- Any `gh` call that **writes** (`pr create` · `pr close` · `pr merge` · tags · repo-settings
  API) must run as the personal account. Flip before, flip back after:
  `gh auth switch --user fcavalcantirj` … `gh auth switch --user <your default account>`.
  Leaving the wrong account active is the bug this rule exists to prevent — always restore it
  in the same turn, even if the command failed.
- Read-only calls need no flip: `GH_TOKEN=$(gh auth token --user fcavalcantirj) gh …`.
- **This repo is public.** Operational notes that name maintainer hosts, shell users, ssh keys
  or credential-file paths do not belong in it, even with no secret values in them. Keep them
  local and hand-carry them.
- Never run `git checkout <ref> -- .` to inspect another ref: it overwrites uncommitted work in
  the tree. Read with `git show <ref>:<path>` instead.

## Golden path for any change
SPEC before code · oracle/TDD first · cite-or-omit · verify the **real path** before
declaring done · land on main. Deterministic where it matters — no LLM in an answer path
that must be reproducible (board ranking, pin assignment, confidence gates).

## North star — Jr runs the catalog by itself (2026-11-17)

**Jr runs the catalog by itself.** Demand (GSC queries and pages, GA4 site search, trends) and the data gauge
decide what Jr works on; measured yield decides how Jr splits each hour between **new boards**, **deepening
existing boards** and **new firmware**; a lane that has yielded nothing long enough hands its item to a coding
agent (the delegate) with a written prompt, one PR, machine-reviewed. Humans hold kill switches and audit
after the fact. Nothing in the loop is a person, a hand edit or a hard-coded list; every constant that steers
is read from a committed file and every decision prints its inputs.

**The model boundary (owner, 2026-11-17): an LLM solves CODE problems, never fills inventory.** The delegate
writes and fixes resolvers, tests and stages; catalog values are produced by deterministic resolvers the hourly
tick runs, so every value is reproducible from the cited page. The one tolerated exception is the daily demand
executor authoring a brand-new board from primary sources under cite-or-omit + the quotes job + guards (one a
day); it is not widened. A work item is never "fill field X on board Y"; it is "write the resolver for vendor V
× field X, with a fixture page and a RED test". Page demand (impressions, `RANKS_POORLY`) may ORDER data work;
it never touches SEO text (titles, descriptions, launch), which stays the owner's.

Measured state when this was written (tick outputs Nov 15 19Z → Nov 17 20Z, 50 ticks): admitted 0, backfilled 0,
recipes 0, topics authored 0; the only steer wire (demand bias) 0.0 for two weeks; the four largest gauge gaps
(pinout 16 %, download_mode 29 %, usb_serial 54 %, dimensions_mm 55 %) had no stage able to write them. The
plan that follows from it: yield ledger + adaptive split, the resolver lane, stall → coding agent, demand
plumbing, switches (`SPEC-espatlas-jr.md` §3d). **Switches:** `jr/autonomy.json` flags turn on only by a
reviewed PR; the matching `JR_*` variable set to `0` is the instant kill; every tick PR ends with an
"Autonomy audit" block.

## Jr's architecture direction (owner-approved 2026-11-28)

Jr grew lane by lane, each lane with its own selector, merger, guard and copied rules; every gap between them
needed a person. The direction, built slice by slice (each one reviewed at its exact head):
- **One registry of PR kinds** (`jr/kinds.py`, human-only): branch patterns, owner labels, switches, timeouts. No
  other file may hold those literals (a stray-literal test guards it).
- **One merger** grown from `scripts/data_merge.py` (trusted code from main, the PR as data, `--match-head-commit`).
- **A timeout is never a veto.** A machine close carries the `jr-timeout` label and the coordinator marker
  (an expiry adds `reason=expired`: a 7-day hold). Only a person's close is a 30-day veto (`jr/pending_prs.py`).
- **Runner logic moves into the repo, deterministic and tested** (the runner gates `jr/runner_gates.py` and the
  agent-review loop `jr/review_loop.py` are on main; the relay and launcher land with PR #2213, the heal supervisor
  with #2222); runner wrappers only set environment variables. LLMs write code; they never relay, merge or fill
  records.
- **Model providers:** OpenAI first, Anthropic second, both kept (the spec lands with PR #2218).
- **Progress is judged by numbers, not by new layers:** fix PRs per week falling, catalog growth rising, the
  scoreboard's consecutive ok days. A new mechanism proposed in answer to an objection is a smell, not a fix.

## How the catalog grows itself (operations, 2026-11-09)

- **Hourly GitHub counts** (`.github/workflows/runtime-popularity.yml`) have **no `schedule:`**: GitHub's
  cron dropped most hourly slots (1 of 6 on 2026-11-07). An operator-run OS timer on the always-on runner
  dispatches the workflow at minute 07 UTC through `scripts/counts-dispatch.sh` (`workflow_dispatch`,
  `publish=true`, `source=host-timer`). Every run's name says who asked: `counts (host-timer)` is
  automation, `counts (manual-testing)` a hand test, and a hand-run is never evidence that automation
  works. Stop: disable the timer on the runner, or set the repo variable `POPULARITY_RUNTIME_ENABLED=0`.
  Details and the unit sketch: `DEPLOY.md` "Hourly GitHub counts"; reader in `apps/api/README.md`.
- **Demand → reviewed work → recorded outcome** (`SPEC-demand-work-consumer.md`, `SPEC-pam-discovery.md`).
  The daily demand runner makes one pass per **source class**, search demand (GSC/GA4) then PAM market
  leads, each with its own one-new-item-per-day slot (2026-11-08; a single shared slot had starved every
  PAM lead); hygiene (quote FAILs) and resolver work (a vendor × field extractor, never a record) are the
  classes the north star above adds. A reservation is a receipt in `docs/demand/work-receipts.json` and a deterministic branch
  `jr/research-<key>`. The operator's coding delegate executes it from `docs/demand/EXECUTOR-PROMPT.md`;
  a relay step pushes the branch and opens the draft `jr-review` PR. After merge the runner verifies the
  deployed result itself: `catalog_search` (the exact public search of a bare SKU term) or
  `catalog_part` (each expected board id at `/api/parts/<id>`, the fuzzy search never closes a name hint).
  **`jr/work_record.py` is the only write path** into the queue/receipts pair for anyone but the broker
  (adopt, validate, link, attempt, settle, retry, check); it refuses any state the broker would defer on. Never
  edit those two JSON files by hand. A live receipt without a PR gets two UTC days of work; from the third it
  is exhausted (never resumed or launched, no longer holds its class), and its own class's daily demand pass settles
  it `abandoned` itself when the remote holds no work for it: every class since 2026-12-12 (SPEC-demand-work-consumer
  "Every class settles its own exhausted work"), the resolver first (#2464, whose pass also reconciles every live
  resolver item each run, so one PENDING proof never blocks the class; universe: registry boards the catalog lacks,
  no daily cap, at most 3 live). An abandoned or rejected item is not started again for 30 days; a person's `settle`
  or `retry` stays available and is never required. `work_record.py launch-state <key>` is the one launch rule for
  the operator's launcher. The relay's R8 (2026-12-07) refreshes a work branch onto main when only that pair conflicts (the second item of a
  day collides with the first once it merges); GitHub runs no pull_request workflow on a conflicted PR, so a demand PR
  showing only the Vercel check is that case, fixed at the next relay, never by a hand merge. **Review of a
  demand PR is the machine's** (2026-11-17): the `quotes` job (every quoted span on a cited page),
  `demand-guard` (the PR changes exactly what its work item says) and the `demand-canary` job that merges at
  the exact head when both switches allow (`jr/autonomy.json` + repo variable `JR_DEMAND_AUTOMERGE`, see
  `DEPLOY.md` "Jr's merge switches"); a person audits after the fact and holds the kill switch. A
  **review-routed tick PR** merges the same way when every recipe it adds carries a PASS evidence receipt
  that `receipt-guard` re-verifies on the live upstream (`tick-canary`, `tick_automerge` +
  `JR_TICK_AUTOMERGE`). **Code PRs** get the same exact-head review from the agent reviewer
  (`docs/REVIEW-CONTRACT.md`): the runner's subscription delegate first (`jr/agent_review.py`, hourly), the
  API lane in `.github/workflows/agent-review.yml` only as a capped fallback when that lane is down; the
  verdict is one marker comment, and the code canary merges on a PASS (`code_automerge` +
  `JR_CODE_AUTOMERGE`, one an hour); a BLOCK is labelled `needs-human`.
- **Jr's tick never re-proposes what a tick PR already holds** (`jr/pending_prs.py`, §6 of
  `SPEC-jr-review-routing.md`): an OPEN tick PR holds every firmware it touches; a tick PR **closed
  unmerged is a 30-day veto of everything it proposed**. Disposing of duplicate tick PRs therefore means
  merge the one you keep first, then close the rest. A renamed upstream binds by GitHub's numeric repo id
  (both names must resolve to the same id); a slug mismatch alone never blocks.
- **Change discipline that worked.** Spec before code; RED test first and quote the RED count; every
  claim labelled `[TEST]` (offline) or `[REAL]` (observed on the live system); an independent reviewer
  reads the **exact head** and the merge is `gh pr merge --match-head-commit <sha>`; isolation in a
  worktree off `origin/main`, never in a shared checkout; two consecutive natural runs matched end to end
  (host receipt ↔ run id ↔ data commit ↔ live value) are the acceptance of an automation, nothing less.
  Coordination with the runner's operator happens in the project's Solvr room; claim a lane before
  editing, release it after.
- **Running the Python suites**: `PYTHONPATH=apps/core/src python3 -m pytest jr scripts -q` with Python
  **3.11 or newer** (older `fromisoformat` cannot read a trailing `Z`; macOS's 3.10 fails two tests on
  main for that reason alone). `jr/test_esp_image.py` and the sandbox tests need
  `pip install -r jr/requirements-image.txt` and a Linux host (`preexec_fn` limits). CI is 3.12.
