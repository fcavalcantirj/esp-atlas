# SPEC — monetization: where to buy, newsletter, donations, and the guard that keeps them away from facts

Status: M1 (where to buy) and M4 (guard) built in the first PR; M3 (donations) and M2 (newsletter) follow in their own PRs.
Owner's plan started 2026-11-27. Owner's rule, verbatim: **"payment buys speed or placement, never a compatibility verdict."**

## 1. What money may never touch

No monetization change edits a record under `data/` (boards, firmware, recipes, socs, modules, brands), a fact field in
`schema/`, a recipe `status`, tier copy, ranking, search order, the first-screen card order, or SEO titles/descriptions.
The only data file a monetization change may write is `data/buy.json`. Two mechanisms hold this:

- **Separation by construction.** `data/buy.json` sits outside `frontmatter.DATA_PATTERNS`, so the index, search, ranking,
  the wizard and Jr never read it. A core test proves the built index is byte-identical with and without it.
- **The guard** (`scripts/monetization_guard.py`, CI job `monetization-guard`), §5.

## 2. M1 — where to buy (`data/buy.json`, `schema/buy.schema.json`)

A board's "where to buy" entry is an identity claim: it must land on the exact product the record describes. Entries are
produced by a deterministic resolver (`scripts/buy_resolver.py`, stdlib only, no LLM) from the pages the record already
cites. Nobody types an entry by hand.

**Allowed host.** The URL's registrable domain equals the registrable domain of the brand record's `url`
(e.g. `shop.m5stack.com` for brand url `https://m5stack.com`).
**Product page.** The fetched page carries schema.org `Product` (or `ProductGroup`) JSON-LD.

The resolver tries three proofs, in order, and keeps the first that yields **exactly one** product page:

| Proof | Rule |
|---|---|
| `cited-product-page` | A URL the record cites (`sources[].url`, `getting_started`) is itself a product page on an allowed host. |
| `doc-table-column` | A cited page has a table whose header cell, reduced to letters and digits, equals the record `name` reduced the same way, and that column holds exactly one allowed-host link that is a product page. |
| `doc-sku` | A cited page states exactly one `SKU:<code>`; a store host it links (allowed host) answers Shopify's documented predictive search `/search/suggest.json?q=<code>`; exactly one candidate's `/products/<handle>.js` has a variant whose `sku` equals `<code>` exactly. |

**Refusals** (kept in `refusals{board_id: reason}` so a reviewer sees why a board has no link): `no-proof`,
`ambiguous` (more than one candidate), `eol` (the maker's product title carries `[EOL]`), `fetch-failed`.
Marketplace searches (AliExpress/Amazon "search for X") are never produced. `kind: distributor` is in the schema for a
later proof with a fixture; v1 resolves maker stores only (spike 2026-11-30: 0 of 5 boards had a vendor-linked distributor
product page).

**Entry:** `{vendor, url, kind, proof, evidence: {cited_url, sku?, column?}, verified}`. Affiliate tags are not data:
they are the owner's accounts (§6) and are applied at render.

**Serving.** `GET /buy/{board_id}` answers `{board, entries}` (empty list when none). The part page fetches it; an error or
an empty list renders nothing (the buy card is optional and never takes the page down).

**Render.** `components/part/WhereToBuy.tsx`, appended as the last aside card (no existing card moves). Each link opens the
maker's page in a new tab, `rel="sponsored noopener"` only when an affiliate tag was applied (`noreferrer` otherwise, like
every outbound link), and an "affiliate link" label sits next to any tagged link. Event `buy_click {part_id, host,
vendor, kind, affiliate}`; it does not also fire `outbound_click`. GA4 already holds 47 of its 50 event-scoped custom
dimensions, so every event here reuses registered names where one fits (`part_id`, `host`, `link_type`, `surface`).

**Affiliate tags** (`lib/buy.ts`). Server env named after the store's registrable domain: `AFFILIATE_ADAFRUIT_COM`,
`AFFILIATE_M5STACK_COM`, `AFFILIATE_SEEEDSTUDIO_COM`, `AFFILIATE_LILYGO_CC`. A value containing `{url}` is a wrapper template (the product URL is URL-encoded into it); any other value is a query string appended
to the product URL. No variable, or a value that does not parse: the plain link and no label.

**Measure.** Baseline (GA4, 2026-11-02..29): `outbound_click` on `/parts/` pages = 40 events / 16 users. The +28-day read is
the weekly Feature usage report (`jr/features.json` row `where_to_buy`).

## 3. M3 — donations

Links to GitHub Sponsors and Ko-fi in the site footer and the firmware page. Source of truth: `.github/FUNDING.yml`
(GitHub's own file); the site derives `https://github.com/sponsors/<handle>` / `https://ko-fi.com/<handle>`; an absent key
renders no link. CI fails when FUNDING.yml and the repo variables `SPONSORS_URL` / `KOFI_URL` disagree. (A Vercel build
cannot read Actions variables.) A FUNDING.yml change redeploys the site (`apps/web/scripts/ignore-build.sh`). Event
`donate_click {link_type: github_sponsors|kofi, surface: footer|firmware}`. Feature row `donate`.

## 4. M2 — newsletter "new firmware for your board"

Double opt-in, one-click unsubscribe, a signup that says what is sent and how often; no third-party script or cookie (a
server route calls the provider); explicit consent checkbox in EEA/UK/CH; no email in the repo, logs or GA4. Provider:
**Resend** (owner's pick, 2026-11-30), **send-only** (2026-12-01: the key Vercel's Resend integration made answers
`401 restricted_api_key` to anything but sending, and the owner cannot make a Full-access one; owner: "we shouldn't need
one"). Resend therefore only sends: the confirmation email (`POST /emails`) and the digest (`POST /emails/batch`).

- **Signup** stores nothing: it mails our own HMAC-signed confirmation link (48 h).
  A repeat signup for the same address within the same UTC hour sends nothing new: the confirmation send carries a
  Resend idempotency key derived from the address (HMAC) and the hour, and the link is signed at the hour's start (so it
  lives 47-48 h); nothing is stored on our side (2026-12-05).
  Its consent box is required. It starts unticked and ticks itself only on the visitor's own action: the top CTA's
  "Subscribe" click, or typing in the email field (owner 2026-12-02). It stays visible, an untick sticks (neither more
  typing nor another CTA click ticks it again), and the emailed confirmation link remains the real consent.
- **Confirm** stores the subscriber in **our own private store**: Upstash Redis Free through the Vercel Marketplace
  (owner's pick 2026-12-01), over its REST API (`KV_REST_API_URL`, `KV_REST_API_TOKEN`, server-side only;
  `lib/newsletter/store.ts`). The store never holds an address in clear: the key is an HMAC id of the lowercased address,
  and the value is the address AES-256-GCM sealed. Both keys are derived from `NEWSLETTER_SIGNING_SECRET`. A store that
  refuses stores nothing, and the confirmed page says so (fail closed).
- **Unsubscribe** is ours, one click (RFC 8058). Every digest email carries `List-Unsubscribe:
  <https://esp-atlas.com/api/newsletter/unsubscribe?t=…>` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click`.
  - A mail client's POST there removes that board. The last board also deletes the sealed address.
  - The body's "Unsubscribe" link opens `/newsletter/unsubscribe`, one button that sends the same POST.
  - A GET never changes anything, so a link scanner cannot unsubscribe anyone.
  - The token names the store id and the board, never the address, is signed apart from the confirm token, and does
    not expire.
- **The feature is off** (no form renders, routes 503) unless the Resend key, the signing secret, the sender and the
  store are all set.

The weekly digest is §7 (on Vercel, deterministic, from the recipes first seen that week). Events `newsletter_shown`,
`newsletter_signup`, `newsletter_confirmed`, each with `part_id`. Baseline: 76 returning users (GA4 `newVsReturning`,
2026-11-02..29). Feature row `newsletter`.

**Top call to action (owner, 2026-12-01: "ONLY on bottom? … on top").** Wherever the form renders (board pages, and the
firmware page when it offers boards), a one-line CTA sits near the top: on a board page right under the header and the
flash CTA, above the picture and Specifications; on a firmware page right under the lead line. It is in the page flow
(never fixed or sticky, so it never covers content) and must sit above the fold at 390×844. Its link is a real anchor to
`#newsletter` (works without JS); with JS a click scrolls to the form (smoothly, or instantly under
`prefers-reduced-motion: reduce`) and moves focus to the first field still to fill (the board select when one must be
chosen, else the email field), and fires `newsletter_cta_click` with `part_id` (when the board is known) and `surface`.
The button glows like the lab badge (a soft accent halo that pulses; static under reduced motion), no banner. Feature row
`newsletter_cta`. Copy is a proposal for the owner, like the form's.

## 5. M4 — the guard (`scripts/monetization_guard.py`)

Runs on every PR (base `origin/$GITHUB_BASE_REF`, else `origin/main`), offline, exit 1 with `::error::` lines:

1. A diff that touches a **monetization path** may change no `data/**` path except `data/buy.json`, no recipe, no
   **ranking/search path**, and no schema except `schema/buy.schema.json`.
2. A diff that touches `data/buy.json` changes no other `data/**` path (a buy change never rides with a fact change).
3. Every monetization source module imports only from its allow-list (no ranking, search, tier or recipe-status code).

The monetization paths, ranking/search paths and allow-lists live in the guard itself; changing them is a reviewed edit of
the guard.

## 6. What the owner holds

Affiliate program membership and tags, the newsletter provider account and sending domain, Sponsors/Ko-fi handles, and every
public string. Each PR body lists exactly what to create and where to paste it.

## 7. The weekly digest (owner, 2026-12-01: "no second Resend key, ever")

The digest runs where the one key already is: a **Vercel Cron** in `apps/web/vercel.json` calls
`GET /api/cron/newsletter-digest` on Mondays at 12:00 UTC, plus a catch-up call at 18:00 UTC (Vercel can miss or repeat
a run; the second call only finishes what the first did not). Nothing runs on the runner and nothing sends from CI.

- **Gate.** The route answers 404 unless `VERCEL_ENV` is `production`, and 401 unless the `Authorization` header is
  exactly `Bearer <CRON_SECRET>`; an unset or shorter-than-16 `CRON_SECRET` rejects everything. The newsletter's own
  config must also be on (`RESEND_API_KEY`, `NEWSLETTER_SIGNING_SECRET`, `NEWSLETTER_FROM`, the store), else 503.
- **Input.** `docs/telemetry/recipes-seen.json` (`{"version": 1, "recipes": {recipe_id: first_seen_date}}`), written by
  Jr's tick (`jr/recipes_seen.py`): append-only, every recipe directory on main that the file lacks gets the tick's UTC
  date; nothing is ever removed or redated. It rides the hourly tick commit as a `docs/telemetry/` bookkeeping path
  (like `home-order.json`), the build copies it (`scripts/recipes-seen.mjs`), and a change to it deploys the site
  (`scripts/ignore-build.sh`) so the cron reads the current file. The first file was seeded from main's first-parent
  history (`python3 jr/recipes_seen.py --seed`: the UTC date of the commit that added each `recipe.md`).
- **The week.** The run's week is the Monday (UTC) of the day it runs; it covers recipes first seen in
  `[that Monday − 7 days, that Monday)`. A recipe counts when the site serves it (the API's `/recipes`, so quarantined
  ones are out) and its status is not `build-target`. Grouped by board, firmware ordered by name.
- **Output.** For each board with new firmware, one email per subscriber following it in our store, sent with
  `POST /emails/batch` (up to 100 per call, with an `Idempotency-Key` from the week, the board and the batch's subscribers).
  - `from` is `NEWSLETTER_FROM`; `reply_to` is `NEWSLETTER_REPLY_TO` if set.
  - Each email carries its own unsubscribe link (§4) in place of the compose placeholder.
  - Same digest, same bytes: the subject, text and HTML (before that substitution) match
    `scripts/fixtures/newsletter/digest-expected.json` in both the TS route and the Python preview.
- **Never twice in a week (a marker in our store).** Before sending, the run claims `nl:sent:<monday>:<board>:<id>` with
  `SET NX` (kept 35 days) for each subscriber, and sends only the ones it claimed. Two concurrent runs therefore send each
  subscriber one email, and a re-run sends nothing.
  - A batch Resend refuses gives its claims back, so the next run (the 18:00 catch-up) sends them. The reply names
    Resend's status and error code.
  - A run that dies between the claim and the send leaves those subscribers without that week's email. At most once,
    never twice.
- **Dry run.** `?dry_run=1` (same gate) returns the week, `store_subscribers` (how many confirmed subscribers the store
  holds across every board; a number only, 2026-12-03) and, per board, the subject, the firmware, the number of
  subscribers and how many already got this week's email. It never sends and never claims.
- **Resend Free's limit.** 100 transactional emails a day and 3,000 a month; a refused batch (`429 daily_quota_exceeded`)
  is not queued by Resend. Not handled beyond the release above (owner, 2026-12-01: one subscriber today; not built).
- **Preview offline.** `python3 scripts/newsletter_digest.py [--week YYYY-MM-DD]` prints the same plan from the
  committed files (dry run only; it has no `--send`).
- **Residual.** A recipe whose seen entry reaches the deployed site only after Monday's runs (a tick outage longer than
  the ~12 h between Sunday and the Monday run) is never announced; it is never announced twice either.
