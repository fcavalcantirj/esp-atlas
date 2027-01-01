# Search demand to reviewed work — implementation contract

Status: implementation contract, 2026-11-06; not an activation receipt. This owns
the broker, automatic execution handoff and outcome verification. It extends the
existing demand/research specs without adding a new cron or changing risk routing.

This extends `SPEC-demand-research-queue.md` and `SPEC-jr-demand-driven.md`.
The miner remains read-only with respect to `data/`. A separate consumer uses an
existing execution cadence; it does not introduce another scheduled job or an
inference availability monitor. Implementation is not activation.

## Required execution path

1. The existing daily demand runner reserves work after mining; the existing daily
   Jr job on the runner (`jr-daily`, hours after the reservation) executes the
   reservation automatically through the operator's coding delegate on the work's
   deterministic branch (2026-11-08; the observation-only checkup job never
   executes). These are the selected runtime hooks, subject to verified integration
   and the configured prompt (`docs/demand/EXECUTOR-PROMPT.md`). The executor's only
   writes into the queue/receipts pair go through `jr/work_record.py` (adopt,
   validate, link, attempt, settle), which refuses any pair the broker would defer
   on. The broker reads the latest committed queue and reconciles
   previously linked work before selecting anything new. Its actual job ID,
   command/prompt, cadence, code revision and run receipt must be recorded locally
   without credentials, recipient tokens or maintainer host paths in public docs.
2. It automatically selects one eligible candidate, researches the exact identity
   against primary sources, and either creates one concrete reviewed/draft PR or
   records a supported deferred/rejected result. It must not depend on a person
   noticing a demand PR. Creating a ticket without a configured executor does not
   satisfy this path.
3. Risky catalog, firmware, compatibility and flashing changes retain existing
   review routing, source-or-omit, required CI and withheld auto-merge behavior.
   Source claims remain `unverified` unless the existing evidence gates permit more.
4. After a linked PR merges, the worker verifies the intended deployed result.
   Only then can it persist a delivered outcome and close the candidate. A merge,
   an HTTP 200, a broad fuzzy hit or a newly created queue entry is insufficient.

## Selection, budget and identity

- Intake includes GA4 zero-result research candidates and eligible GSC UNRESOLVED
  demand items. GSC impressions/clicks/position remain GSC metrics; do not invent
  GA4 submit/empty counts. Preserve the source snapshot, exact signal window and
  source-specific metrics in each work receipt. Overlapping windows are not totals.
  Order (2026-12-14): among startable search demand items the class starts the GSC
  item with the most impressions (its `metrics`, the snapshot's window), the term
  order breaking a tie; a GA4 site-search item follows every GSC item, and a missing,
  non-numeric or non-finite impressions value ranks as 0 (never an error). It used to
  start the first by name: "esp 32 s31" (12 impressions)
  before "esp32 firmware list" (28) on 2026-12-14.
  A GSC term its own landing page already answers is no work (2026-12-16,
  `demand_broker.answered_search_term`, read from the snapshot item alone), and the broker reads only the shapes it
  measured: a term that IS an ASCII e-mail address (a local part of letters, digits and . _ % + -, "@", dotted host
  labels ending in a 2-63 letter label; "fnk0104s,contact@freenove.com" only contains one); a term that landed on
  `https://esp-atlas.com/firmware/<slug>` (a question that firmware's page answers); a term that is the name of the
  `https://esp-atlas.com/parts/<slug>` page it landed on ("esp c6" on /parts/esp32-c6; names compare by their letters
  and digits of any script, NFKC-folded, so "ESP32-S3 开发板" names a board, not the chip). A landing page in any
  other form says nothing, and any other term, a web address included, qualifies as before. A term that landed on a
  chip page without naming the chip still qualifies: "fnk0104s" landed on /parts/esp32-s3 and became a board.
  Measured: of the 7 GSC terms ever admitted, that one delivered; the other 6, none of which delivered, have these
  shapes (`jr/test_demand_broker.py` replays every committed GSC row of the 7), and every firmware or parts landing
  page in the committed snapshots has that one form (949 rows, 34 pages, 2026-12-17). A general address or URL
  parser was tried and dropped: each review round of #2893 found a new input it misread.
  PAM potential identity gaps join as typed `pam_feed` research work under
  `SPEC-pam-discovery.md`; they retain original minimal feed provenance without a
  fabricated search window or metrics. Existing work is recovered before any new
  work of its own class.

- Hard cap, per source class (decision 2026-11-08, replacing the initial single
  shared slot that starved market leads behind daily search demand): the two
  classes are search demand (GSC/GA4) and PAM market leads (`pam_feed`). Each
  class starts at most one new work item per UTC day and keeps at most one
  outstanding catalog-authoring item; one action per broker pass. The daily runner
  makes one pass per class (search first, then PAM), so a day with new search
  demand still starts one feed lead. Reconciliation is allowed at the cap. An
  interrupted/retried item consumes the same slot, not another one. The
  fail-closed checks over the whole pair (unreadable receipts, unknown statuses,
  orphan receipts, inconsistent closures) block both classes.
- Research window (decision 2026-11-12, after `pam-63e3`, the AI-Thinker ESP32-CAM, was retried on
  2026-11-11 and 2026-11-12 against the same missing manufacturer source and kept the PAM class from
  starting anything else): a live receipt without a PR may be worked on its start day and the next
  UTC day (`MAX_WORK_DAYS = 2`, counted from `retry_on` when a human re-armed it, else `started_on`).
  From the third day it is **exhausted**: the broker never resumes it, the operator's launcher never
  launches it, and it no longer holds its class, so the next candidate of that class may start. Its
  class's own daily pass settles it `abandoned` when the remote holds no work for it (every class since
  2026-12-12: "Every class settles its own exhausted work" below). A person's `work_record.py settle`, or
  one more window (`work_record.py retry`, allowed only on an exhausted receipt), stays available and
  is never required. The window is
  computed from `started_on`, which main always holds; attempt stamps live on the work branch and
  reach main only with a PR, so a count of attempts would never fire where the broker reads.
- Research capacity (2026-12-16): since the window burns by the calendar, no class starts an item while
  `RESEARCH_MAX_LIVE` work items without a PR are live and not exhausted (`jr/research_work.py`). It equals
  the research lane's runs a day (`jr/providers.json` `max_runs_per_day.research`, 3; a test keeps them
  equal). The daily demand pass (11:15Z) starts work before the day's one launch (16:20Z; `ops/runner/jobs.json`,
  a test keeps that order), so that launch finds at most 3 items and each live item gets a run on each day of its
  window. Measured: on 2026-12-14 six items were live
  for three Claude runs, and the other three fell to the OpenAI worker, which cannot research. Waiting
  work stays `new` in the queue and starts when a slot frees; it is checked after each class's own cap.
  `work_record.py launch-state <key>` is the one rule the launcher applies to a receipts file (main's
  or a branch's): `free`, `busy` (a PR, attempted today, or terminal) or `exhausted`.
  A retry needs no hand cleanup: a work branch whose tip is an ancestor of `origin/main` carries no
  work, so the launcher never reads its receipt (an old copy of main's) and deletes such a local branch
  itself (`DROP <key>`); a branch with commits beyond main keeps its own receipt's answer.
  The launcher passes the coding lane the git identity its sandbox cannot read (GIT_AUTHOR_*/GIT_COMMITTER_*
  from the operator's environment, else the exec clone's `user.name`/`user.email`; with neither it skips the
  item before any provider run) and resets the exec clone (`reset --hard`, `clean -fd`) before and after each
  delegate run, so a failed run's uncommitted leftovers never block the next checkout.
  It never cleans or detaches while a delegate is alive (`relay.delegate_alive`, the relay's own defer test: a
  delegate is alive for THIS clone when a process runs its own script `delegate_coder.py` with `--repo` this
  clone, so a shell naming the file or a delegate in another clone does not count): the
  detached Claude fallback can outlive the lane, so a launcher run that starts with one alive defers, an item
  is skipped before its run, and after a run the tree is left to that delegate and the relay is not called.
  After its items, and on a day with none, the launcher starts the relay passes as a detached process of its own
  and exits: one pass every 15 minutes, until two passes in a row relay, ready and refresh nothing, and at most 10
  passes; never while a delegate is alive, never in a dry run. Detached, like the delegate, the passes are outside the
  daily unit's 30-minute TimeoutStartSec (`KillMode=process`) and its `jr-delegate.lock` (the child gets no inherited
  descriptor beyond 0-2), so the lock still covers only the delegate runs. Every item edits the tail of the demand pair, so each merge of the day conflicts the others, and only the
  next relay pass refreshes them (R8). On 2026-12-15 the last pass ran at 16:35Z, the batch's first merge landed at
  16:37:56Z and conflicted #2854, and no relay ran again until the next launch; on a day with no eligible item, no
  relay ran at all.
- Candidate key: normalized term plus its current lifecycle opening date, so a
  permitted future reopening is distinguishable from a retry. Derive a stable
  opaque work ID and deterministic branch name from that key. Never derive shell
  commands, URLs or paths by interpreting raw search text as instructions.
- Recover the lifecycle date from committed candidate state or an existing remote
  work marker. A crash before the initial queue publication must not cause a new
  calendar date or a sliding source window to generate a second work identity.
- Read candidate status, source, original signal window and prior work references
  from committed state. Preserve them in the work receipt and PR description.
- `new` permits research only. `validated` permits authoring only with a readable
  identity/primary-source receipt; a bare status flag is not proof of a board.
  `linked` resumes/reconciles its work; `closed` is skipped until the existing
  reopening rule actually creates a new lifecycle.
- Distinct physical SKUs stay distinct, including ES3C28P/ES3N28P and FNK0104S/A/B.
  A shared family token, sibling datasheet or generic chip match is insufficient.
- Unsupported identity, ambiguous interpretation, inaccessible primary evidence,
  a full review backlog or unavailable APIs defer without guessed catalog facts.
- The separate agent may propose a reviewed intake/resolver code repair for a
  search-defect candidate. This does not add a model to deterministic answer paths
  or let the hourly script silently change its own gates.

## Idempotence and failure recovery

- Use the existing single-writer lock, or a lock shared by all invocations of the
  consumer. Document its scope; do not claim global exactly-once behavior from a
  host-local lock.
- Before creating work, reconcile deterministic branches and PRs/issues in all
  states, including closed and merged ones. An unreadable/truncated listing is
  not an empty listing and permits no blind create.
- Persist/recover the daily reservation and work ID. A crash after a remote create
  but before a local save must recover that same remote work by ID/branch rather
  than create another PR. An uncertain write response triggers readback before
  another attempt. Queue/state writes remain atomic and preserve the previous
  valid file on failure.
- The daily producer's first pass may recover an existing PAM branch/open PR from
  validated cached provenance, even if fresh search demand is eligible or a feed
  refresh fails. New PAM work still requires a successful current-catalog feed
  refresh; cached classification alone never opens a new work item.
- Never overwrite a newer queue, another candidate's state, human review decision,
  linked work or previously recorded outcome while publishing bookkeeping.

## Outcome evidence

- Record the linked PR URL and merge SHA, expected catalog IDs/query behavior,
  deployment revision, verification timestamp and actual response IDs/status.
- `delivered` requires a merged reviewed change and its specific live postcondition.
  A sibling result or missing expected ID leaves the candidate linked/deferred.
  The validation receipt may list `forbidden_ids` (sibling SKUs it ruled out, disjoint
  from `expected_ids`); a live result returning any of them alongside the expected set,
  or returning only part of that set, is not delivery.
- Closure evidence carries the reservation's original source/window/metrics, never the
  queue's later refreshed sliding window.
- Exact-model catalog work requires the complete declared expected-ID set, without
  additional sibling/unknown results. Order is irrelevant. An explicit forbidden
  ID cannot also be accepted as an expected target; malformed IDs remain pending.
- Closed-unmerged work is explicitly rejected/abandoned, with its reason; it is
  never labelled delivered. Unreadable merge/deployment/search state is deferred.
- Preserve original GA4 source/window/counts and historical classification evidence.
  Do not generate fake production searches or analytics events to demonstrate flow.

### Machine review of a demand PR (2026-11-17)

The owner's review of a researched record was, in practice, three mechanical checks and a merge: the
schema and the live citations (already CI), each quoted sentence appearing verbatim on a cited page
(by hand), and the two demand files changed only through `jr/work_record.py` (by hand). The North
star is that none of this needs a person, so each becomes a CI job a PR must pass:

- **`quotes`** (`scripts/check_quotes.py`, pull requests only): every double-quoted span of at least
  12 characters embedded in a changed record's frontmatter values (any field but `sources`) must appear
  on at least one of the record's cited URLs, compared after the same normalization on both sides
  (whitespace collapsed, curly quotes and dashes straightened, soft hyphens dropped, case folded; a
  GitHub `blob` URL read raw, a PDF read with pypdf). PASS when a readable cited page holds it; FAIL
  when every cited page was readable and none does; INCONCLUSIVE when a cited page could not be read
  (timeout, bot wall, 429, 5xx, unparsable PDF) and no readable page holds it — the sources-live rule:
  a server that will not answer is never evidence against a citation. Only FAIL fails the job. A YAML
  scalar merely written with double quotes is not a quote (values are read after `yaml.safe_load`).
- **`demand-guard`** (`scripts/demand_guard.py`, `jr/research-*` pull requests): the queue candidate `<KEY>` (from the
  branch name) is `linked` to exactly this PR and nothing else in the two demand files changed; the ids added under
  `data/boards/**` are exactly its `expected_ids`, no `forbidden_id` appears in the diff, and the demand
  files changed only in `chore(demand):` commits. A refresh of the branch is not such a change: a two-parent
  merge of main whose `docs/demand` equals git's automatic merge of its parents is not counted (2026-11-19);
  a merge with anything typed into those files, a hand-resolved conflict included, is.
- **Canary auto-merge** (`scripts/demand_canary.py`, job `demand-canary`): on a `jr/research-*` PR, when
  every job it needs is green (schema, tests, jr-tests, quotes, demand-guard, jr-pr-guard, g2-guard,
  ledger-guard), `jr/autonomy.json` has `demand_automerge: true` (turned on by a reviewed PR) AND the
  repository variable `JR_DEMAND_AUTOMERGE` is not `0` (the kill switch, no PR needed), the quotes check
  re-run on the changed records has no FAIL and no INCONCLUSIVE, the job marks the PR ready and requests
  `gh pr merge --auto --match-head-commit <head>`: the merge lands only when every required check is green at
  exactly that head. There is no daily limit (2026-12-12, owner: "no cap."; the old D4 let one `jr/research-*`
  PR merge a UTC day, which capped every class, the universe class's new boards included, at one a day). A quote FAIL gets a PR comment
  naming the quote and the label `needs-human`; the receipt stays live, so the executor's next attempt
  fixes it (re-read the page, quote as written or omit). An INCONCLUSIVE page is re-checked on the next
  run. The 11:15Z `catalog_part` verification stays the recorded outcome. A person audits after the fact
  (the first five canary merges at their exact heads) and holds the kill switch; nobody waits for one.

### Hygiene: quote FAILs become work (class `hygiene`, 2026-11-17)

A third source class beside search demand and PAM leads, with its own one-new-item-a-day slot and its
own pass in the daily run (after PAM). Its source is `jr/quote_run.py`: in the run's worktree,
`scripts/check_quotes.report` judges every catalog record's quoted spans against the pages it cites
(pages fetched once, four at a time, inside a time budget) and lands the FAIL rows as
`docs/demand/quote-report.json` — only when the rows changed, like the PAM state; `complete: false` when
the budget ran out. The broker (`jr/demand_broker.intake`) turns each FAIL row of a COMPLETE report into
one candidate: source `quote_check`, term `quote fix <id>`, key `fix-<sha256(record, report date)[:24]>`,
provenance the row itself (`quote: {record, id, report_date, quotes, urls}`), no window, no metrics. A
record with open quote work is never reserved twice; a later report that no longer lists a record leaves
its open work to recover (the receipt carries the candidate snapshot, as PAM's does). The executor's path
is `docs/demand/EXECUTOR-PROMPT.md` "Hygiene work": quote the page as written or drop the claim, touch
only that record, `expected_ids` = the record's id, kind `catalog_quote`. Closure
(`jr/demand_closure._catalog_quote_receipt`): at the merge, `git show <merge sha>:<record>` is re-checked
by the same `check_quotes` rule through the closure's page getter, which reads a page as `check_quotes.fetch_page`
does: a GitHub release page together with its file list (`release_files_url`, #2925; 2026-12-22: the getter read
the tag page alone, so `fix-d5b3f3ae3b2bbb85debcb368` (#2980), whose record quotes a file of the clackups/draftling
v1.0.1 release, stayed FAIL at the merge while the day's quote report passed it); PASS (or no quoted text left)
delivers, FAIL and INCONCLUSIVE stay pending and are recorded. Like every kind's, the receipt carries `query` (the
candidate's term) and `contains_merge` (the merge is an ancestor of the revision the run mined), which
verify_resolution's shared rules read (2026-12-12: without them a PASS stayed "receipt checks a different query";
fix-f980089da0041561e9522636, merged 2026-11-28, held the hygiene class for 14 days). An unreadable or absent report starts no
hygiene work and says so; every fail-closed rule of the pair applies unchanged.

Acceptance: `jr/test_research_work_hygiene.py`, `jr/test_hygiene_work_intake.py`,
`jr/test_demand_closure_catalog_quote.py`, `jr/test_quote_run.py`, `jr/test_demand_run_hygiene.py`,
`scripts/test_check_quotes.py` (the report).

### Resolver work: a gauge gap becomes CODE for the delegate, never a record (class `resolver`, 2026-11-17)

The model boundary (owner, 2026-11-17; `CLAUDE.md` "North star"): an LLM solves code problems, never fills
inventory. The fourth source class ranks the boards gauge per vendor × field (`scripts/data_completion.per_vendor`)
in `jr/resolver_run.py`: rows with at least 3 boards of one vendor missing one field the hourly backfill writes
(`jr/board_backfill.BACKFILL_FIELDS`; 2026-12-12: a gap in a field no stage writes, pinout = `io.gpio_pins`,
form_factor or usb_connector, has no extractor to deliver, and 4 of the class's first 6 failures were such
gaps), ordered by boards
missing, then by page demand (GSC impressions of those boards' `/parts/<id>` pages in the day's snapshot,
`RANKS_POORLY` count; demand may ORDER data work, never touch SEO text), then vendor and field. The report is
`docs/demand/resolver-report.json`, landed only when the ranking changed, always complete (no network). The
broker turns each row into one candidate: source `gauge_gap`, term `resolver <vendor> <field>`, key
`resolver-<sha256(vendor, field, report date)[:24]>`, provenance the row (`resolver: {vendor, field, missing,
records, boards, report_date}`); a vendor × field with open resolver work is never reserved twice, nor one whose
last resolver work closed `rejected` or `abandoned` within the queue's `reopen_after_days` (30) of the run (the key
carries the report date, so before 2026-12-10 such a gap came back under a new key with every new report: adafruit
form_factor was reserved three times in five days); a delivered gap is not held, its remaining boards are a new
lifecycle. Among startable gaps the class starts the one with the most boards missing (the report's own rank; it
used to start the first by name, 3 boards before 26). The
executor's path is `docs/demand/EXECUTOR-PROMPT.md` "Resolver work": fixtures saved from the vendor's pages,
a RED test, the extractor, registered for the vendor and field; only `jr/**` changes. `scripts/demand_guard.py`
R5 for this class: no `data/**`, no workflow, a changed `jr/test_*.py`, the vendor named in a changed `jr/`
path, `expected_ids` = the row's boards. Closure kind `resolver_live` (`jr/demand_closure._resolver_live_receipt`):
for each expected board, the record on main now carries the field and did not at the merge sha (`gained`);
PASS at min(3, expected) gained, else PENDING and the item stays live for a second delegate run with the
backfill log. Measured worklist on 2026-11-17: adafruit × download_mode 20 boards, espressif × dimensions_mm
17, m5stack × download_mode 14, m5stack × usb_serial 13, m5stack × pinout 12.

**Resolver work settles (2026-12-05).** On main that morning all four resolver receipts were `reserved`: two
merged and PENDING (0 of 13 and 0 of 20 boards gained), two that never got a PR. The pass reconciled only the
first live item every day, so the second was never checked and the class never started anything else. The
demand job's resolver pass (`demand_broker.resolver_pass`) now:
1. settles resolver work that is exhausted (the research window above) **and** has no trace on the remote (no
   deterministic branch, no PR in any state, the listing complete) as `abandoned`, through
   `work_record.settle`, reason `research window over: no PR in 2 UTC days (started <date>)`. For this class the
   human settle of an exhausted item is the machine's; an uncertain listing or any remote trace settles nothing.
   The closed candidate frees its vendor × field: the next report's row for it is a new item.
2. reconciles every live resolver item, each by its own `resolver_live` verdict: one found PENDING is skipped
   for the rest of the pass (`plan_work(skip=…)`) and stays live, so it never holds the class. A merge alone is
   never `delivered`: a resolver that writes nothing stays PENDING.
The relay (`jr/relay.py` R6) opens a resolver PR ready, because the agent reviewer never looks at drafts; when the
delegate already opened the branch's PR itself as a draft, the relay marks that one draft ready (`gh pr ready`) and
reports `{"action": "ready", "pr": N}`, while board and hygiene drafts stay drafts for the demand canary's D6
(2026-12-07: #2539 waited 17 h as a draft).
Before it pushes a branch that has no PR yet, the relay (R3) also runs the demand guard's own commit rule (R6 of
`scripts/demand_guard.py`, main's code) over the commits since the merge base: every one that touches `docs/demand/`
has a `chore(demand):` subject, a clean merge of main not counted. A branch the guard must refuse is never pushed or
opened; the key defers with the guard's words. A demand PR has no timeout, and an exhausted receipt whose PR is open
is never settled, so a PR opened in that shape waited for a person (2026-12-19: the delegate committed its `validate`
write inside the `fix(catalog):` commit of #2980; every content rule passed, only R6 failed; the owner merged it on
2026-12-21). The executor prompt names the two commits apart (the record or code alone, then each `work_record.py`
write as `chore(demand):`).
Before it pushes, opens or readies a branch, the relay (R8) checks `git merge-tree` against origin/main: when only
the demand pair conflicts (the second item of a day, after the first merged; GitHub runs no pull_request
workflow on a conflicted PR, 2026-12-07 #2581), main's `work_record.py refresh` transplants the branch's own
receipt and candidate onto main's pair as a merge commit, pushed without --force; a conflict in any other path
defers to a person. An OPEN PR already on the branch, of any class, draft or ready, is refreshed the same way, but
only when the remote branch still equals the local tip: the launcher relays each item right after its run, so the
second item's PR opens before the first merges, and that merge conflicts it (2026-12-14/15: #2819, #2821 and #2854
waited with only the Vercel check, all three conflicting in `research-queue.json` alone). The one other remote it
refreshes is the local tip plus clean merges of main and nothing else, the shape GitHub's update-branch writes (each
added commit has two parents, the first the commit before it, ending at the local tip, the second on origin/main's
first-parent chain, and a tree equal to the clean merge of the two). That proves every byte the refresh starts from is
the local tip's or main's; it does not prove GitHub wrote the merge, and need not. Jr's chores retry brings a demand PR behind main up to date that way, and when the next
demand merge then conflicted its pair, the relay deferred forever and the chores retry cannot update a conflicted
branch (2026-12-19: #2920; acceptance `jr/test_relay.py`). The push disarms any
auto-merge queued for the old head and the demand canary judges the new one; a closed or merged PR is never touched.
The resolver pass closes its own verified work whatever an earlier pass of the run closed ("Every class closes its own
work", below; `jr/test_demand_run_closure.py`).
The `resolver_live` receipt now carries `query` and `contains_merge`, which verify_resolution's shared rules read
for every kind (without them a PASS stayed "receipt checks a different query"), and a delivered resolver or quote
item no longer needs a GSC window in its evidence. Acceptance: `jr/test_resolver_receipts.py` (main's pair of
2026-12-05 as fixtures).

Acceptance: `jr/test_research_work_resolver.py`, `jr/test_resolver_work_intake.py`, `jr/test_resolver_run.py`,
`jr/test_demand_run_resolver.py`, `jr/test_demand_closure_resolver_live.py`, `scripts/test_demand_guard.py`
(resolver R5), `scripts/test_data_completion.py` (per_vendor).

### Universe work: a registry board the catalog lacks becomes one board item (class `universe`, 2026-12-12)

Owner, 2026-12-12: "find new boards, fill its specs, search for firmware, test on actual hardware, publish,
repeat … ALL MUST BE AUTONOMOUS", and on the one-new-board-a-day cap: "no cap.". Measured on main `703f6376`: no
board entered the catalog since 2026-11-30; the search and PAM passes print `noop: no open candidate needs work`
(all 19 PAM leads done since 2026-11-26), while `data/board_universe.json` (scripts/build_board_universe.py,
generated 2026-09-07) holds 706 entries (408 arduino-esp32, 298 pioarduino) of which 541 resolve to no catalog
board (`jr/board_alias.resolve_entry`), 212 of them pioarduino. Every pioarduino entry carries `vendor` and
`vendor_url`, the vendor's product page; an arduino-esp32 entry has no product URL and is not a lead in this slice.
The fifth source class turns those registry boards into board work, one board per item:

- **Leads** (`jr/universe_leads.py`, pure, from the worktree's committed universe and catalog; refreshing the
  universe itself is not this class's job). A lead is a pioarduino entry that (1) resolves to no catalog board
  (explicit aliases of `jr/board_aliases.json` included); (2) is not the same board as any universe entry that does
  resolve, by board_alias's own compact rules applied entry to entry (an arduino-esp32 twin may resolve:
  `adafruit_qtpy_esp32s3_nopsram`); (3) has a `soc` the catalog has a record for; (4) is not a **generic core
  definition**: its name, without a leading "Espressif", contains the word "generic", or is an ESP32 chip name
  followed only by "Dev Module"/"Module", or only by memory words (`16MB`, `4 MB`, QIO, QD, OPI, PSRAM, Flash).
  Entries board_alias's compact rules make the same board (equal compact id or name, or containment with only the
  vendor as prefix and a memory SKU as suffix; same soc) are ONE lead, represented by the smallest universe key.
  On main: 212 unmatched pioarduino entries, 6 generic (`esp32dev`, `esp32-p4`, `esp32-p4_r3`, `esp32-solo1`,
  `esp32s3_120_16_8-qio_opi`, `esp32-s3-fh4r2`), 1 catalogued through its twin, 2 entries of one Freenove board:
  **204 leads**.
- **Lead fields are hints, never catalog facts** (as `SPEC-pam-discovery.md`): `key` and `entries` (universe keys),
  `name_hint`, `chip_hint` (the soc), `vendor_hint`, `brand` (the catalog brand the vendor names, else null),
  `page` (the vendor's product page: the research start) and `registry_url` (the pinned registry file). The
  candidate: source `board_universe`, term = `name_hint`, provenance `universe: {lead, generated, registry: {name,
  repo, ref, url, fetched}, listed_on}`, key `universe-<sha256(lead key, listed_on)[:24]>`, `listed_on` the run date
  the item joined (a later lifecycle of the same board is a new key, as search work's opening date is).
- **Order**: leads whose vendor is a catalog brand (a brand record or a board folder) first, because the executor
  then has that vendor's site, brand folder and sibling records to follow, and those vendors are where the
  catalog's search demand already lands; then the term, then the key. Deterministic; the plan starts the first
  startable lead.
- **Cap**: no daily new-item cap for this class (owner: "no cap."). At most `UNIVERSE_MAX_LIVE = 3` universe
  receipts are live at once: machine capacity, `jr/providers.json` allows 3 Claude + 3 OpenAI research-lane runs a
  day shared with every class, and the launcher runs each eligible live receipt once a day. A pass's intake joins
  at most 3 new leads (the remote listing stays bounded). Every other class keeps `MAX_NEW_PER_DAY = 1`.
- **Never twice**: a lead joins only when none of its entries belongs to an open universe candidate, to one closed
  `rejected` or `abandoned` within the queue's `reopen_after_days` (30) of the run (#2685's hold), or to one closed
  `delivered` at any age (the board is catalogued under the id the executor chose, which board_alias may still not
  match). A lead whose term is another source's candidate term (search, PAM, hygiene, resolver) is skipped: that
  identity owns its work, as for PAM leads.
- **The pass** (`demand_broker.universe_pass`, after the resolver pass in `jr/demand_run.py`): (1) universe work
  that is exhausted (the research window) with no remote trace is settled `abandoned` through `work_record.settle`,
  as the resolver pass does; (2) every live universe item is reconciled or resumed and then skipped for the rest of
  the pass (`plan_work(skip=…)` holds RESUME as it holds a pending RECONCILE), so no item holds the class; (3) new
  items start while fewer than 3 are live. It closes its own verified work whatever an earlier pass of the run
  closed ("Every class closes its own work").
- **Executor and review**: `docs/demand/EXECUTOR-PROMPT.md` "Universe work": ONE board from the vendor's primary
  sources, cite-or-omit, the registry entry a lead (a fact read in the pinned registry file may be cited to that
  file only for what the file states). Only `data/boards/<brand>/<id>/board.md` is added: `scripts/demand_guard.py`
  R5 and the relay's R3 board shape refuse any other `data/**` path, and the PAM path never authored a brand record
  (measured: `data/boards/arduino/` has no `data/brands/arduino`). Verification kind `catalog_part`, its
  `expected_ids` the authored id. The branch `jr/research-universe-<24 hex>` is the `research` kind
  (`jr/kinds.py`): the demand canary merges it at its exact head (its D4 still merges one `jr/research-*` PR a day,
  unchanged here). No human-only file changes. `jr/research_work.py` is tag-pinned: the gates run it from
  `jr-trusted`, and the tag's `demand_guard` already judges a universe board PR as a board (R2-R5 read no source).
- **Measured** (offline replay of main's universe, catalog and demand pair, gh faked, 2026-12-12): 204 leads, 68
  of a catalog brand; one pass reserves `featheresp32-s2`, `adafruit_qtpy_esp32s3_n4r2`, `arduino_nesso_n1` and
  stops at the live cap; the other four classes plan as before over the result. The first lead (page
  `adafruit.com/product/4769`) sits beside the catalog's `adafruit-feather-esp32-s2` (which cites `product/5000`):
  whether they are one board is the executor's research, and if they are, its `rejected` path ("already
  catalogued as <id>") holds the lead 30 days.

Acceptance: `jr/test_universe_leads.py` (the builder, main's universe as a fixture), `jr/test_universe_work.py`
(class, key, receipts, the live cap, intake holds, the pass, work_record, launcher key, relay shape, the demand
job's fifth pass).

### Dead-source work: a cited link that died becomes one record fix (class `dead_source`, 2026-12-12)

Owner, 2026-12-12: "even this checks, should be automated. lets say an script, no llm, tries http code for board
assets, not 200, insert this om a qeue … and daily consume from LLM to proper fix, maybe, with a clear pipeline so we
dont recursevely waste tokens", and "ALL MUST BE AUTONOMOUS". Measured that day: `scripts/check_sources_live.py`
checks every cited `sources[].url` once (ALIVE 200/301/302/403; DEAD 404/410 or a request error that is neither a
timeout nor a network error; INCONCLUSIVE 429/5xx after its retries, a timeout, a network error, any other status).
It only prints, and the CI job `sources-live` is a non-blocking tracker: nothing repaired a dead link. That day: 1063
URLs, 2 DEAD, 16 INCONCLUSIVE. Both DEAD are `images.pinout` assets on docs.waveshare.com
(`waveshare-esp32-s3-rlcd-42`, `waveshare-esp32-s3-touch-lcd-349`). The cited docs page still answers 200, but it now
shows other images ("-HW-", "-ProductSize-"). So the fix needs judgement: a replacement official asset that shows the
same thing, or the field and its citation omitted. Later the same day the first live run of `jr/source_run.py` over
main's catalog (fd7bad4d) took 159 s for the same 1063 URLs: 0 DEAD, 12 INCONCLUSIVE, and both Waveshare assets
answered 200 `image/webp` again. One 404 is no evidence a link is gone; the two-run rule below exists for that. The
sixth source class turns such a record into one fix item:

- **Its own class, not hygiene.** Hygiene's one slot a day is shared by every source in the class, and its pass
  reconciles one live item and stops. On 2026-12-12 that item, `fix-f980089…`, had been pending since 2026-11-28
  (#2748). A dead-source item in that class would have waited behind it, and every dead-source start would have
  taken the quote fixes' slot. Its own class keeps the quote class exactly as it was, with its own slot and its own
  pass.
- **The report** (`jr/source_run.py`, deterministic, no LLM). In the run's worktree, every `sources[].url` of every
  catalog record is checked once through `check_sources_live.check_url`: the script's own status rule, retries and
  User-Agent, not a copy. Eight URLs are checked at a time, inside a 240 s budget. The result is
  `docs/demand/source-report.json`, `{version 1, date, complete, records, dead, counts}`, landed only when `records`,
  `dead` or `complete` changed (counts alone never land it).
  - `dead` holds this run's DEAD urls, with their detail and the records that cite them: the next run's memory.
  - `records` holds, per record, the `{field, url, detail}` entries whose url was DEAD in this run AND in the
    previous committed report's `dead`. That is two consecutive daily runs: a page that is down for one day is no
    work.
  - INCONCLUSIVE is never listed, in either list.
  - `complete` is false when the budget ran out before every url answered, or when more than a quarter of the urls
    were INCONCLUSIVE (then the network is the problem, not the sites). An incomplete report starts no new work.
  - Any error is `deferred`, and the previous report stays.
- **The candidate.** Source `source_check`, term `dead source <id>`, key `dead-<sha256(record, report date)[:24]>`,
  provenance the row (`dead_source: {record, id, report_date, dead}`), no window and no metrics.
  - Only a COMPLETE report starts work.
  - A record with open dead-source work is never reserved twice.
  - A record whose last dead-source work closed `rejected` or `abandoned` within the queue's `reopen_after_days`
    (30) of the run is held, as #2685 holds resolver gaps. An unreadable `closed_on` holds too.
  - A record listed again after the hold, or after a delivery, is a new key, because the key carries the report
    date.
- **The pass** (`demand_broker.dead_source_pass`, the sixth pass of `jr/demand_run.py`, after universe). The report
  itself is refreshed earlier, before the hygiene pass, and the run line names it (`sources …`). The pass does three
  things, in order:
  1. It settles dead-source work that is exhausted (the research window, `MAX_WORK_DAYS`) and has no remote trace
     as `abandoned`, through `work_record.settle`, as the resolver pass does (#2464). No person settles it.
  2. It reconciles every live item by its own verdict. A PENDING item is skipped for the rest of the pass, so it
     never holds the class.
  3. It starts ONE new item a day (`MAX_NEW_PER_DAY`).

  It closes its own verified work whatever an earlier pass of the run closed ("Every class closes its own work").
  No recursion: an item gets delegate
  runs only while it has no PR, for at most `MAX_WORK_DAYS` UTC days (the launcher's `launch-state`). After that it
  is abandoned and held for 30 days. A merged item is only ever re-read, never re-run.
- **The executor** (`docs/demand/EXECUTOR-PROMPT.md` "Dead-source work"):
  - Re-read the record's cited official page(s).
  - Replace each dead url with the current official url that shows the same thing (same field meaning; cite it),
    or remove the field and its citation (cite-or-omit).
  - Touch only that record. Never invent, never cite a non-official host.
  - Validation: `expected_ids` is `[<id>]` and the kind defaults to `catalog_source`.
  - Title: `fix(catalog): <id> dead sources (demand work <key>)`, opened as a draft. The relay's R3 shape
    `dead_source` is the record (M) plus `docs/demand/`.
  - The `schema` job's `new_link_check.py` already fails a replacement url that is a confirmed 404/410.
- **Review**:
  - `scripts/demand_guard.py` R5 for this source mirrors hygiene: the only `data/**` change is a MODIFICATION of the
    report's record, and `expected_ids` is its id. This is a human-only file, changed here.
  - The guard runs from `jr-trusted`, with the tag's `jr/research_work.py` (tag-pinned). Until a person moves the
    tag past both, a dead-source PR fails R5 there ("records added [] != expected_ids") and stays open, unmerged.
    No run is spent on it, because it has a PR.
  - The branch `jr/research-dead-<24 hex>` is the `research` kind (`jr/kinds.py` unchanged), so the demand canary
    merges it once the guard passes.
- **The closure** (kind `catalog_source`, `demand_closure._catalog_source_receipt`). At the merge, every
  `sources[].url` of `git show <merge sha>:<record>` is read once through the closure's injected getter.
  - Each final status is judged by `check_sources_live.status_verdict`, the script's own status sets. A getter
    error is INCONCLUSIVE.
  - Every url ALIVE is PASS: delivered.
  - Any DEAD is FAIL, and any INCONCLUSIVE is INCONCLUSIVE. Both stay pending, with those urls named on the run
    line.
  - The receipt carries `query` (the candidate's term) and `contains_merge` (the merge is an ancestor of the
    revision this run mined). `research_work.verify_resolution`'s shared rules read both for every kind. #2748 is
    the lesson: the `catalog_quote` receipt lacked them, and a PASS never settled.
  - The getter (urllib) follows redirects, so the closure judges the final status. A redirect to a 404 is DEAD
    there, while the script calls the 301 ALIVE: stricter, never laxer.

Acceptance: `jr/test_source_run.py` (the report: the two-run rule, never INCONCLUSIVE, incomplete on budget and on
network trouble, unchanged lands nothing, a deferral keeps the previous report, the default path is
check_sources_live's own `check_url`), `jr/test_dead_source_work.py` (class, key, kind, launcher key, relay shape,
provenance, intake holds, the pass, work_record, the closure through `verify_resolution`, the demand job's wiring),
`apps/core/tests/test_check_sources_live.py` (`status_verdict` is the rule `check_url` applies), `scripts/test_demand_guard.py`
(dead-source R5).

### Every class settles its own exhausted work (2026-12-12)

Owner, 2026-12-12: "aim at 100% autonomous", "ALL MUST BE AUTONOMOUS". No step of the loop may wait for a person.
Before this change only the resolver pass (#2464) and the universe and dead-source passes settled their own exhausted
work. An exhausted search (`gsc_query`, GA4), PAM (`pam_feed`) or hygiene (`quote_check`) receipt stayed live until a
person ran `work_record.py settle` or `retry`. Measured on main `fd7bad4d`: `pam-63e3…` was settled on a hand-opened
branch, `jr/settle-pam-63e3…` (#1685). `2e75f1b7…` was re-armed with `retry` on 2026-12-07 (its `retry_on`) and settled
`rejected` the same day (#2578). One rule now holds for every class:

- **Exhausted work settles itself.** Before it plans, every class's daily pass settles each exhausted receipt of its
  class (the resolver, universe and dead-source passes only when they may close, as before; the research window above: no PR on main after `MAX_WORK_DAYS` UTC days) as `abandoned`, through
  `work_record.settle`, with the reason `research window over: no PR in 2 UTC days (started <date>)`. The receipt must
  have no trace on the remote: no deterministic branch, no PR in any state, and the listing complete.
  - The step is `demand_broker.abandon_exhausted`, the resolver pass's step of #2464 (`_abandon_exhausted` before,
    made public for `jr/demand_run.py`). It is unchanged except that it selects receipts by class
    (`research_work.class_of`), so the search class covers GSC and GA4 alike.
  - An uncertain listing, any remote trace (an open PR above all) or a refused settle settles nothing. The run line
    names the receipt.
  - Then the pass plans exactly as before. The class starts its next item in the same run when its own rules allow it
    (its daily cap, the remote listing, the holds below).
- **A PR closed unmerged** is settled `rejected` by the RECONCILE closure (`verify_resolution`) wherever the work is
  linked on main, unchanged. A closed PR on the branch of work never linked on main is a remote trace, so it is not
  settled: `resolver-3c85c6dc…` (#2539 closed unmerged) was settled on a hand-opened branch,
  `chore/settle-3c85c6dc-20261207` (#2575), and that case still needs one.
- **The hold.** An item closed `abandoned` or `rejected` is not started again for the queue's `reopen_after_days`
  (30). After that, a new attempt follows the class's own key rule:
  - Search: the closed queue row holds the term. The GSC intake never adds a term the queue already holds, so a
    closed GSC term stays closed, as a delivered or rejected one has since 2026-11-06.
    `research_queue.update_queue` reopens a GA4 term only `reopen_after_days` after its `closed_on`, as a new
    lifecycle (a new opening date, so a new key).
  - PAM: a lead whose key has any receipt is never proposed again (`pam_leads.candidate_leads(handled_keys=…)`). A
    changed feed fingerprint is a new identity, so a new key.
  - Hygiene: a record whose last quote work closed `rejected` or `abandoned` within the window is held, as dead-source
    records and resolver gaps are (#2685's hold). An unreadable `closed_on` holds too. After the window, the record
    listed on a later report is a new key, because the key carries the report date. A delivered record is not held.
  - Resolver, universe and dead-source: unchanged.
- **These settles never take a later pass's closure turn.** The search, PAM and hygiene passes settle on every run,
  whether or not an earlier pass of the run closed linked work. Their settles never make a later pass plan-only
  (`Decision.turn_closed` in `jr/demand_run.py`). A RECONCILE closure still does, and so do the resolver, universe and
  dead-source passes' own settles, exactly as before. So the three classes settle on the same run, and the resolver,
  universe and dead-source passes get the same `close` as before.
- A person's `settle` and `retry` stay available but are never required.
- `jr/research_work.py` is tag-pinned (the gates run the `jr-trusted` copy until a person moves the tag). Its only
  change here is the words the plan names an unsettled exhausted item with. No human-only file changes.
- **Measured** (offline replay of one daily run over main's `docs/demand` at `fd7bad4d`, gh and git faked, one receipt
  per source seeded through the broker on 2026-12-10: a GSC term, the PAM lead `ESP32-C3-DevKitM-1`, the quote fix of
  `adafruit-feather-esp32-s2-tft`). On 2026-12-12 the run settles all three `abandoned` in passes 1-3. Then search and
  PAM plan `noop` (nothing else is open), and hygiene reconciles its live `fix-f980089…`, pending since 2026-11-28.
  `work_record.py check` reports 0 problems. The same replay on the code before this change settles nothing, and names
  all three "needs a human settle or retry".

Acceptance: `jr/test_demand_self_settle.py` (the three classes settled on one run, each pass only its own class, a
remote trace or an incomplete listing settles nothing, the next item the same run, the holds, the later passes'
`close` unchanged, `work_record.py check` clean), `jr/test_research_work.py` (the plan's words).

### Verification must match the actual defect

The validation receipt declares a verification kind. For missing catalog content
found by an exact search term (a bare SKU), verify exact public search IDs at a
deployment containing the merge (`catalog_search`). For a missing BOARD named by a
hint that is not an exact search term (every PAM lead: "Arduino Nano ESP32" is 132
fuzzy results, never one), verify each expected id at the exact public part
endpoint and each forbidden sibling's absence there, at a deployment containing the
merge (`catalog_part`, 2026-11-08; `jr/work_record.py validate` writes it as the
default kind for `pam_feed` work). For a miner-resolver repair, verify a fresh
successful miner run at code containing the merge, its resolved target and expected
classification. The receipt must name the same merge and be observed on the current
UTC day; HTTP success alone is insufficient.

### Autonomous RECONCILE closure (broker, 2026-11-06)

A linked item that is never verified never closes, and an open linked item is RECONCILE on
every run, so it blocks all new work, PAM leads included. The daily broker therefore verifies
it itself (`jr/demand_closure.py`, called from `demand_broker.reserve`):

- On RECONCILE for a committed `linked` candidate with exactly one linked PR, read that PR
  through the injected `gh` (`state`, `mergedAt`, `mergeCommit`). Unreadable PR state, several
  linked PRs or a candidate absent from the committed queue stay pending. Several PRs on the work's
  deterministic branch defer the closure, as they defer START.
- `demand_resolution`: the observation is this run's miner result: the snapshot just mined,
  at the catalog revision mined (`wt.base_sha`, passed in explicitly by `demand_run`).
  `exit_code` 0 is recorded only because the broker runs after a successful mine (a failed
  mine never reaches it). `contains_merge` is true only when `git merge-base --is-ancestor
  <merge> <revision>` says so; a negative or unknown answer is false. `resolved` and `gap` come
  from the one snapshot item whose own term is the candidate's term. A wording merged into
  another item (`raw_terms`) is not proof, because the group's `resolved` describes its first
  wording, so that case stays pending. `checked_at` is the run's UTC clock, so a merge that
  lands mid-run stays pending.
- `catalog_search` (live search, 2026-11-06): the observation is a live public search read
  through a getter injected into the closure (`demand_run.run`'s default is
  `demand_closure.default_fetch`: stdlib urllib, 10 s timeout, `Cache-Control: no-cache`). It
  GETs `https://esp-atlas.com/api/status` for the Deploy component's full 40-hex `revision`,
  `https://esp-atlas.com/api/search?q=<term>` for the exact `results[].id` and
  that response's own full 40-hex `revision`, then `/api/status` again. The search
  revision and both status revisions must match. `contains_merge` is
  `git merge-base --is-ancestor <merge> <revision>` through the injected `git`. The receipt is
  exactly `http` (200), `deployment` (the revision), `ids`, `query` (the candidate's term),
  `checked_at` (UTC now), `merge_sha`, `contains_merge`. A missing, short, non-hex or changed
  revision (including a missing, malformed, or different search revision), a
  non-200, a timeout or network error, or unreadable JSON builds no receipt: pending,
  nothing written. Missing, extra or sibling ids are pending by `verify_resolution`'s exact-set
  rule. Without an injected getter no live search is invented (pending). An unmerged PR is never
  searched. It runs only on RECONCILE inside the existing daily demand run: no new scheduler, no
  LLM, never `/api/intent`. A delivered history entry names the `deployment`, not a snapshot.
- `catalog_part` (live parts, 2026-11-08): the observation is read through the same injected
  getter. It GETs `https://esp-atlas.com/api/status` for the Deploy component's full 40-hex
  `revision`, then for every `expected_ids` entry `https://esp-atlas.com/api/parts/<id>` (200 with
  that very `id` in the body is present; 404 is absent, a readable "not yet"), for every
  `forbidden_ids` entry the same endpoint (200 is a forbidden sibling present; 404 is absent), then
  `https://esp-atlas.com/api/search?q=<expected id>` (the id must be among `results[].id` and that
  response's own `revision` must equal the deployment's, binding the part reads to one deployment),
  then `/api/status` again. The receipt is exactly `kind` (`catalog_part`), `http` (200),
  `deployment`, `ids` (the expected ids present), `missing`, `forbidden_hits`, `query` (the
  candidate's term), `checked_at`, `merge_sha`, `contains_merge`, `forbidden_prior`. Any other status, a timeout,
  unreadable JSON, a changed or mismatched revision builds no receipt (pending, nothing written). A
  missing expected id or a present forbidden id is pending by the judge's exact rule. A
  `catalog_search` receipt never satisfies `catalog_part` work, nor the reverse.
  **A forbidden part the catalog already held is not a sibling (2026-12-30).** A `forbidden_ids` entry with a record
  at the merge's first parent (`data/socs/<id>/chip.md`, `data/modules/<id>/module.md` or
  `data/boards/<brand>/<id>/board.md`, one `git ls-tree` of that revision) was in the catalog before the work, so the
  work did not create it. It is listed in `forbidden_prior`, is not read, and is never a forbidden hit. A listing git
  cannot give, or a receipt without a merge sha, skips nothing. Measured 2026-12-30: `universe-47d63a3eb068a9f5db9d85df`
  (DOIT ESPduino-32, #2885 merged 2026-12-16) forbade `esp32-doit-devkit-v1`, catalogued since 2026-11-30, and had
  been pending as "live catalog also serves forbidden sibling parts" every day since the merge, holding one of the
  universe class's live slots.
- **A deployed revision the run's clone does not hold yet is fetched once (2026-12-31).** `contains_merge` asks
  `git merge-base --is-ancestor <merge> <revision>` in the runner's clone, which `demand_run` fetched at the run's
  start. A main commit merged and deployed after that fetch is a revision git does not know, and it answers neither
  yes (0) nor no (1) but an error. Then, and only for a full 40-hex revision, `contains_merge` runs one
  `git fetch -q --no-tags origin <revision>` (the commit and its ancestry; no ref moves, only `FETCH_HEAD`) and asks
  again. Its answer is the second answer. A failed fetch, a short revision, or a second answer other than 0 stays
  false, as before. The fetch never runs on a yes or a no. Measured 2026-12-31: the run fetched main at 11:15Z,
  the hourly tick PR merged at 11:20:04Z and was live at 11:20:43Z, and the universe pass read that deployment.
  `universe-47d63a3eb068a9f5db9d85df` stayed pending with "receipt does not observe a revision containing this
  merge" although its merge (2026-12-16) is an ancestor. The 11:00 tick PR merged after 11:15Z on 4 of the 8 days
  from Dec 24 to Dec 31.
- `research_work.verify_resolution` is the only judge and is not weakened by the broker.
- `delivered`: the queue candidate becomes `closed` with `outcome` = the verification evidence,
  `closed_on`, and one appended `history` entry (`event: closed`, carrying any earlier `outcome`
  as `previous_outcome`); the work receipt becomes
  `delivered` with a `resolution` object carrying the same evidence. Provenance, attempt and
  linked work are kept; earlier history is never rewritten; rows are never deleted.
- `rejected` (PR closed unmerged): the receipt becomes `rejected`; the queue candidate becomes
  `closed` with `outcome.status: rejected` and its reason. It stays `closed` rather than a new
  `rejected` queue status because `plan_work` treats an unknown status as blocking every run,
  and the reopening rule applies only to `closed`. A rejection is never labelled delivered.
- `pending`: nothing is written; the reason is reported on the run line.
- Both files are written with the queue's atomic writer under START's compare-and-swap guard,
  extended to both files: if either changed since the call read it, neither is written. The
  queue closes first (the reverse order would leave a settled receipt beside a `linked`
  candidate, which would RECONCILE on every run). If the receipts write then fails, the queue
  is restored to the exact bytes the call read, and only while the queue still holds exactly
  the bytes this closure wrote. A queue another writer changed after the closure's write is
  never overwritten. Every such failure is a `defer`, never a closure.
- An inconsistent pair is a candidate `closed` by a closure (its last `history` entry is
  `event: closed` naming the `work` id) while a receipt for that work id is still live (not
  delivered, rejected or abandoned). It arises only when the receipts write and the restore both
  fail, or a foreign queue write wins the race. `plan_work` reports it as blocking (no new START,
  so no PAM lead either) until a human settles that receipt; nothing repairs it automatically.
  `demand_run` refuses to publish while the run's queue and its landing receipts hold such a pair
  (even a PAM-only publication that would not stage the queue: refusing errs safe).
- After a closure, the broker re-plans once in the same call. The next eligible candidate starts
  only if `new_pam`, `MAX_NEW_PER_DAY`, remote recovery and every other existing gate allow it.
  The outcome reports both the closed key and the newly started key. On 2026-11-06 itself the
  daily cap is already used by the closed item's own reservation, so the re-plan defers.
- `demand_run` lands `research-queue.json` and `work-receipts.json` in the demand PR whenever a
  closure changed them, including on an otherwise unchanged demand day. It recognizes a closure
  only from the broker's explicit result, never from before/after file bytes, so a file another
  writer changed is never landed as this run's work. The broker also hands that result to a
  caller-supplied list as soon as both files are durable, so the closure still lands if the
  re-plan then raises. Its second pass is the PAM class's own pass (`source_class`, 2026-11-08):
  it runs after every search pass, recovers/reconciles existing feed work from its durable
  snapshot even when the feed refresh failed, and starts a new lead only after a successful
  refresh (`new_pam` = the refresh succeeded, 304 included).

  **Every class closes its own work (2026-12-22).** Each class pass (search, PAM, hygiene, resolver, universe,
  dead-source) verifies and closes its own linked work in every run, whatever an earlier pass of the run closed; the
  broker hands each closure to the run as soon as both files are durable, and the run lands them all in its one demand
  PR, as a universe pass closing two items in one run already did (2026-12-21, #3034). The rule it replaces, "a run
  closes at most one item" (2026-11-08, when one daily slot served every class), later "a run's closures stay with
  the first pass that closes", starved every class that runs after one that closes: the universe class closes work
  most days and runs fifth, so the dead-source class (sixth) never verified `dead-0018a98ab00715bcf5ca7e0c` (#2920,
  merged 2026-12-21) or `dead-3a0ab8db424f74af5480287b` (#3013, merged 2026-12-20); both PASS when verified.

  **One remote read per run (2026-12-23).** The run asks GitHub once for the deterministic branch listing and once
  for each branch's PRs, and every class pass of that run judges the same answers. An answer GitHub did not give (a
  non-zero exit), or one that does not read as JSON, is never kept: the next pass asks again, as before. Nothing in the run creates a branch or a PR
  before its one publication, so no pass sees less of the run's own state than before; a change someone else makes
  while the run is going is seen by the next day's run, as a change made just after the run already is. Every other
  call (a PR's view, the publication, the superseded-snapshot close) still reaches GitHub each time. Measured
  2026-12-23: each step of each pass listed the PRs of all 36 deterministic branches on the remote, one call per
  branch (34 of them belong to a merged PR, and merged branches stay), about 300 calls in the dead-source pass alone.
  The run grew from 8.4 min (2026-12-16) to 13.2 min (2026-12-21), and on 2026-12-23 the 900 s kill of
  `scripts/jr-demand.sh` stopped it in its sixth pass, so none of its closures landed. The same dead-source pass on a
  copy of that day's main, with each listing asked once, took 47 s instead of 224 s, with the same four outcomes.

The first genuine candidate identified is GSC `fnk0104s`, snapshot 2026-11-05,
window 2026-10-08..2026-11-05: 22 impressions, 1 click, position 8.2, UNRESOLVED.
Public search already returns `freenove-fnk0104s`. Its new work is therefore a
MINER resolution defect, not a missing board or a broken public search. Completion
requires a new actual miner result resolving that exact board with a covered gap,
while FNK0104A/B remain distinct. Existing controller work must be reconciled before
creating a duplicate. Adopting existing work must be reported as adoption, not a new
autonomously authored PR.

## Required acceptance cases

1. Closed ES3C28P on current main: actual worker run is a no-op, zero new work.
2. New candidate: the configured worker performs source research automatically;
   no catalog write before identity validation. A ticket-only path fails acceptance.
3. Validated exact-model candidate: one specific draft/review PR and persisted link.
4. Same-day rerun, concurrent invocation, crash-after-create and unknown response:
   one work ID/branch/PR, recovered state, no duplicate and no extra budget slot.
5. Daily cap/backlog cap/API outage: no new work; existing work still reconciles.
6. Unreviewed risky change, sibling SKU or unsupported source: no auto-merge or
   verified/flashable promotion.
7. Merged PR plus stale/wrong live response: candidate stays open.
8. Merged PR plus exact live postcondition: outcome and closure persist on main,
   with original provenance and a readable verification receipt.
9. A live receipt without a PR on its third UTC day is exhausted: the broker's plan neither
   resumes nor reconciles it and starts the class's next candidate; the class's daily pass settles it
   `abandoned` when the remote holds no work for it, and the plan names it while it is not settled;
   `launch-state` answers `exhausted`; `retry` re-arms it once for a new window and is refused on
   a receipt that is not exhausted.
10. Report controlled fixture results, configured activation, an actual no-op run,
   and the first genuine production candidate outcome as separate evidence tiers.

The broker/runtime implementation, configured existing worker and first genuine
end-to-end receipt remain required. This contract and its offline oracles alone
must not be described as a deployed or self-growing system.
