# The esp-atlas dark factory — pipeline design

Status: design for the owner's review, 2026-12-04. Built on the 30-day study of the running machine (numbers below are
measured on that day; every later number comes from the same queries, re-run). Nothing here is a new layer: it is the
existing lanes wired into one loop, two sources added, one lane added, one wire closed.

## The loop

> Site must be alive. Complete the info of what we have. Understand what and how people are searching.
> Align catalog and URL slugs towards it. Repeat.

```
          ┌───────────────────────────── REPEAT: hourly tick · daily senses · weekly measure ─────────────────────────────┐
          ▼                                                                                                                │
   ① SENSE ────► ② LEDGER ────► ③ DECIDE ────► ④ ACT ──────────────► ⑤ SHIP ────► ⑥ MEASURE ────► ⑦ ALIVE ──────────────┘
   what people    one table       split by        GROW · COMPLETE ·     canaries,     each change vs      the site shows
   search & how,  of demand       measured        ALIGN — code only,    switches,     search at 14 d,     what changed,
   what exists    + supply        14-day yield    cited, guarded        veto memory   yield per lane      what is verified
```

Parts of it are recursive on purpose: a page ALIGN creates new search data that SENSE reads; a COMPLETE run raises a
board's gauge, which DECIDE re-splits on; a GROW record becomes a MEASURE row that re-weights the sources it came from.

## ① SENSE — what people search, and how; what exists to be catalogued

| Sense | Reads | Writes to the ledger | Cadence | Today | Change |
|---|---|---|---|---|---|
| S1 search demand | Search Console queries + pages (`jr/demand.py`) | term, impressions, clicks, position, landing page, gap class | daily | 34 terms; 4 rank poorly, 1 uncovered, 6 unresolved | none |
| S2 site search | GA4 `search_submit`, zero-result queue (`jr/demand_research.py`) | term, events, zero-result | daily | queue 0 entries | verify the event reaches the queue (6 ask-box users/28 d is low, 0 is suspicious) |
| S3 Trends discovery | **rising related queries** for a committed seed list (`cardputer firmware`, `m5stick firmware`, `t-deck firmware`, `esp32 firmware`, `esp32 web flasher`, each board's name) | new names with `source: trends:<seed>`; interest score | daily, one call per seed, capped | re-weights 5 terms only; empty since Dec 3 (429) | **new**: official Trends API once approved; `pytrends` with the 429 retry (#2435) until then |
| S4 supply | GitHub topics (29 seeds), **GitHub repos shipping an esp-web-tools manifest**, Launcher (weekly poll), pamfinds products/specs (identity leads only) | firmware/board candidates with `source:` | hourly / daily | Launcher 0 left; topics 2/48 units; PAM 2 gaps | **new**: the web-flasher source (builder, in flight) |
| S5 our own gauge | data-completion gauge (`docs/telemetry/data-*.md`), pages with 0 impressions at 28 d | field gaps per board; pages earning nothing | daily | pinout 17 %, download_mode 31 %, 59 of 123 boards with zero firmware, 13 without a picture | 0-impression list built 2026-12-05: the judge snapshot's `zero_impression_28d` (catalog `/parts/*` and `/firmware/*` pages minus Search Console's 28-day pages) and the daily line `S5: N pages earned nothing in 28 d` |

A sense never asserts a fact. Trends, PAM, topics and stars are leads; the record is built from a cited primary source
by the existing admit/executor paths or it is omitted.

## ② LEDGER — one table

`docs/demand/<date>.json` stays the ledger. Each item gains `sources: [gsc|ga4|trends|github|pam]` (an item may come
from several), the yield of its lane (§⑥) and a `trends_ok` flag with the error when Trends was not read. Built
2026-12-05: `sources` (gsc, ga4, trends: what the demand miner reads) and `lane_yield` (the `demand` lane's newest row
of `lane-yield.jsonl`, or null) on every item; `trends_ok` on the snapshot. Git-tracked,
diffable, read by the hourly tick exactly as today (`jr/demand_signal.py`).

## ③ DECIDE — split by measured yield, not by units attempted

`jr/allocator.py` today splits each tick into backfill 2 / firmware 4 units from the gauge alone. The change is one wire:
the allocator reads `docs/telemetry/yield.jsonl`, the outcome loop's 14-day impressions per shipped page for each lane
(GROW, COMPLETE, ALIGN), and gives the next tick's units in proportion, with a floor so no lane starves and a cap so no
lane runs alone. Items inside a lane rank by demand weight (as today). Every decision prints its inputs in the tick
report (as today). Deterministic, reproducible from the two committed files.

## ④ ACT — three lanes, all code, all cited

| Lane | Does | Mechanism (exists → change) | Yield metric |
|---|---|---|---|
| **GROW** | new firmware, new boards, new recipes | admit lane + guards + receipts + veto memory (exists) fed by S3+S4; executor one cited board a day (exists); **recipe discovery for the 59 zero-firmware boards**: for each board name/aka, the GitHub search the topics source already uses, matched on the repo's own README naming the board, into the same admit lane | impressions at 14 d per record added |
| **COMPLETE** | fill the gauge's gaps: pinout, download_mode, usb_serial, dimensions, pictures | backfill stage + resolver lane (exist). Measured 2026-12-04: the resolver lane is a structural dead end, not a delegate failure: the relay opens `jr/research-resolver-*` PRs as **drafts**; the agent reviewer skips drafts and that prefix, the code canary skips drafts, the demand gates do not run on a draft code PR (#2204 open since Nov 28 with only Vercel checks), and a new `jr/vendor_extractors/<vendor>.py` fails the trusted-closure test until a person lists it (#2253). Fix: resolver PRs open ready and route to the code reviewer; `jr/vendor_extractors/` becomes a TAG_PINNED directory (the gates already run it from the trusted tag); a reservation with no PR after 2 days is cancelled and the field moves to the next vendor; **image resolver** from the vendor page's product image, cited like `images.photo` | gauge points gained per unit; impressions at 14 d per completed page |
| **ALIGN** | catalog and URL slugs match how people search | **new stage** `jr/stage_align.py`: for a page whose top search phrase (≥ 50 impressions/28 d) differs from its slug or title, derive the new slug/title deterministically from the record's cited `name`/`aka` plus the phrase; write the 301 to `data/redirects.json`; keep canonical; sitemap `lastmod`; never touch a page changed in the last 14 d; the outcome loop judges it at 14 d and **reverts a loser automatically**. First targets: the 4 chip pages (`esp32 s2/c5/c6/s3`, 313 impressions at positions 20–58) and `advanceos cardputer` (pos 8, no record). **Measured 2026-12-05: detection live since Dec 5; redirects wait for the first covering name** (1 candidate, `/firmware/area512` ← "term512", 71 impressions, and no cited name carries it: TERM512 is a separate display-and-case project named in Area512's README; the chip pages' slugs already name the chip and no single query reaches 50; `advanceos cardputer` has no record, which is GROW) | clicks and position at 14 d vs the page's own 14 d before |

**The ALIGN rule (2026-12-05, `jr/judge_store.align_changes`).** A candidate is a page whose top query over 28 days
(≥ `align_min_impressions`, 50) names a word its slug and title do not (`judge_detect.align_mismatches`). It becomes a
change only when one of the record's **cited names** carries every missing word (case, hyphen and space insensitive):
`name`, then each `aka` entry when a source cites the `aka` field. The new slug is that name slugified; the old URL
becomes a 301. No covering name = no change, with the reason. Slug only: a title is SEO text, the owner's. The daily
judge post prints `align: N candidates, M changes (…)`. The redirect file, the alias routing, the no-404 test, the
revert rule, the `align` kind and the allocator lane are built against the first day M ≥ 1: a stage that cannot
change a page is unverified.

No lane needs an LLM. The only LLM use is the coding delegate: writing a resolver (code + fixture + RED test) when COMPLETE
stalls, on the `research` lane (the launcher's demand work: Claude first since 2026-12-13, since research needs the web
and the OpenAI sandbox has none), or a self-heal fix, on `coding` (OpenAI API first, then the subscription login on the
Pi). Cap: the existing `jr/providers.json` `max_runs_per_day` (coding 3, research 3, review 12 a UTC day; no new file),
then stop for the day; `JR_PROVIDER_<NAME>=0` kills a provider. A coding run is measured by PRs delivered (today: 0 in 8 days).

## ⑤ SHIP — unchanged

`scripts/data_merge.py`, the canaries, the kinds registry (`jr/kinds.py`, two new kinds: `jr/align-*`, `jr/discover-*`),
the switches in `jr/autonomy.json` and their `JR_*=0` kills. People hold kill switches and audit after; nothing waits on
a person.

## ⑥ MEASURE — the loop's feedback, closed

The outcome loop exists (`outcomes-*.json`: pages added/modified per lane, Search Console impressions 7/14 days before
and after; W46: 45 tick-added pages earned 886 impressions at 14 d). Two changes: it writes a per-lane yield row to
`docs/telemetry/yield.jsonl` every week (read by ③), and a per-page row for every ALIGN change (read by the revert rule).

## ⑦ ALIVE — the site shows the loop

Deterministic, from the catalog's own git data and the lab: the home's live line (exists: counts, newest), plus
**"changed this week"** (records added/completed/aligned, from `git log` on `data/`), **"verified on real hardware"**
(lab verdicts, exists as the badge), and `/status` showing the last tick, the gauge and the scoreboard. Weekly: the 360
(`jr/report_360.py`, the queries of the 2026-12-04 study as a script) posted to the ledger room. Its lab, self-heal and
LLM-runs lines read the files the operator's jobs write (`lab.json`, `heal-incidents.json`, `model-lanes.json`) from
`JR_OPERATOR_STATE_DIR`, the operator's state dir, when it is set, and from the judge's own state dir otherwise.

## Cadence and jobs on the Pi (hermes cron, existing names)

| Job | Cadence | Stages |
|---|---|---|
| `jr-tick` | hourly | ③ DECIDE, ④ GROW/COMPLETE/ALIGN units, ⑤ SHIP, S4 topics slice |
| `jr-demand` | daily 11:15Z | S1, S2, S3, S4 PAM, ② ledger |
| `jr-daily` | daily 16:20Z | executor: one cited board; COMPLETE's coding run under the cap |
| `esp-atlas-counts` | hourly | stars |
| `jr-lab` | continuous | VERIFY on real boards |
| `jr-telemetry` | daily | S5 gauge, 0-impression pages |
| `esp-atlas-daily-checkup` | every 2 days today | should be daily: it is the relay that pushes branches and opens PRs |
| weekly | Sunday | ⑥ yield rows, ⑦ the 360 |

## Day one, with today's numbers

- GROW: Trends rising queries for the 5 seeds + the web-flasher search: candidates measured by a spike before the stage
  ships (the gate: ≥ 1 new admit candidate a day on average over a week). PAM's 2 gaps (ESP32-CAM, Freenove WROVER
  kit) to the executor.
- COMPLETE: cancel the 4 stuck Adafruit reservations; the resolver rota moves to the vendor with the most boards lacking
  `pinout`; pictures for the 13 boards without one.
- ALIGN: the 4 chip pages and `advanceos cardputer`.
- ALIVE: "changed this week" on the home; `/status` shows the factory.

## Build order (each a PR off main: spec section → RED test with its count → build → exact-head review)

1. LLM cap in `jr/providers.json` (coding 3, review 12 a day) + lane order; cancel-after-2-days rule for resolver reservations; checkup job daily.
2. S3 Trends discovery stage (official API application prepared for the owner; pytrends+retry until approved).
3. S4 web-flasher source (builder, in flight) and the recipe discovery for zero-firmware boards.
4. ⑥→③ wire: `yield.jsonl` written weekly, read by the allocator.
5. ALIGN stage with `data/redirects.json`, the revert rule and the redirect test (no URL ever 404s).
6. Image resolver (COMPLETE).
7. ⑦ ALIVE: changed-this-week, `/status`, `jr/report_360.py` weekly.

## The judge (owner, 2026-12-04): GA and GSC must always increase

Every week the factory is judged by two curves, read from the same pulls the weekly telemetry already makes
(`jr/telemetry.py`): **Search Console impressions and clicks (28-day window)** and **GA4 engaged sessions and flash
users (28-day window)**. Up week over week = the loop works. Flat or down = we did it wrong, whatever else shipped; the
week's changes are the first suspects and the ALIGN lane's are reverted first. The weekly 360 prints both curves with
the week's changes beside them. Baseline on 2026-12-04: 28-day GSC clicks 372 (vs 129 the window before), GA4 adjusted
engaged sessions 494 (vs 220), flash users 107 (vs 43).

## When the judge moves: GUARD (the feeling a person has, made deterministic)

Owner, 2026-12-04: "when GA/GSC numbers drop, what's the plan? a week of strong analysis, store data so we can compare
over time, and do something if it happens. Spikes up and down must be taken into consideration. A daily and a weekly
report, in the afternoon."

**Store** (daily, `jr-telemetry`, committed): `docs/telemetry/judge/<date>.json` with Search Console clicks,
impressions, CTR, position for the site and the top 300 pages and top 300 queries; GA4 engaged sessions, users, flash
events, per landing page; the sitemap's indexed-page count; the uptime checks. Git is the time series: any day can be
compared with any other, forever.

**Detect** (daily, deterministic, both directions): 7-day sums against the previous 7 days and against the same 7 days
four weeks ago, plus a per-day spike test (a day more than 2.5× or less than 0.4× its trailing 28-day median).
Clicks or engaged sessions **−10 % = WATCH**, **−20 % = ALARM**; any page with ≥ 20 clicks/28 d losing ≥ 50 % of
its 28-day mean = **page alarm**; indexed pages −5 % = ALARM; two uptime failures in a day = ALARM. **An upward spike is
investigated the same way** (which page, which query, what we changed before it), because a win we can explain is a
win we can repeat. Thresholds live in a committed file and are printed with every verdict.

**Diagnose** (same run, from our own records): the suspects are what WE changed in the 14 days before the move, joined
with the pages that moved: ALIGN renames/redirects, deploys of `apps/web` (commit list), records added or changed on
those pages, sitemap/robots/canonical changes, 404 and 5xx counts from the uptime checks. The verdict names each
suspect with its evidence, or says "no change on our side in the window" (then the cause is external: index,
algorithm, season, a mention somewhere).

**Act** (automatic, only what we can prove and undo): ALARM → freeze the ALIGN lane (`align_automerge` off for the
day), revert every ALIGN change in the window (the 301s stay, the names go back), post the incident with the suspects
table. A deploy in the window with 404/5xx rising → the incident asks for a Vercel rollback (the owner's token; one
command, named in the message). Nothing else is automatic: records are never removed by a drop; a WATCH only reports.
An upward spike with a suspect on our side → that change's kind gets more units next tick (the yield wire).

**Report** (deterministic, to the ledger room and Telegram, afternoon owner time, 17:00 −03 = 20:00Z):
- **daily**: yesterday's clicks, impressions, engaged sessions, flashes vs the day before and vs the 28-day median;
  spikes either way with their page/query; open WATCH/ALARM; what shipped yesterday.
- **weekly** (Sunday): the two curves over 8 weeks, the week's changes beside them, per-page winners and losers,
  incidents and what the curve did after each; the week's verdict in one line: up / flat / down, and why.

## The tripwire (below the judge)

Records a day > 0 for 7 consecutive days (scoreboard 7/7); the weekly added-files table rising; each new source ≥ 1
candidate a day on average; ALIGN changes measured at 14 d with losers reverted; LLM spend ≤ the cap every day and the
loop still producing with `JR_LLM=0`; CI ≈ 10 min; `scripts/validate.py` 0 errors; every record cited.

## Beyond the box (options, not scope, for the owner to pick later)

- **"People also search"** strip on every record page, from our own Search Console data: internal links that align the
  site to real phrasing without touching slugs.
- **Our own neat feeds** (`/api/products.json`, `/api/specs.json`, like pamfinds') so other sites and LLMs cite esp-atlas
  as the source; `llms.txt` already exists.
- **Lab verdict in search snippets** (structured data `review`/`itemReviewed` on tested recipes).
