# esp-atlas-web

Next.js (App Router + TypeScript) frontend over `esp-atlas-api`. Per
`INTERFACE-SPEC.md`'s "smart API, dumb client" rule: this app never
re-implements search ranking or wizard scoring — it only calls the backend,
renders the response, forwards user input, and shows loading/error states.

## Install

```bash
npm install
```

## Configure

Copy `.env.example` to `.env.local` and point it at your running API (default
already matches):

```bash
cp .env.example .env.local
# NEXT_PUBLIC_API_URL=http://localhost:8000
```

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_API_URL` | Browser-side API base. Unset in production (same-origin `/api`). |
| `NEXT_PUBLIC_REPO_URL` | GitHub repo for "Edit on GitHub" / contribute links (override in a fork). |
| `NEXT_PUBLIC_SITE_URL` | Canonical URL for metadata, sitemap and robots. Default `https://esp-atlas.com`. |
| `NEXT_PUBLIC_GA_ID` | GA4 measurement ID. Production deployment defaults to `G-66L7SDXKJZ`; previews need a separate ID. |
| `NEXT_PUBLIC_GA_ENABLED` | `0` disables collection; `1` enables a preview only with an explicit test ID. Production deployment is enabled by default. |
| `NEXT_PUBLIC_GA_DEBUG` | `1` tags every event with `debug_mode` for GA4 DebugView. |
| `API_INTERNAL_URL` | Server-side API base (server components, sitemap) when the Vercel defaults don't apply. |

## Run

With `esp-atlas-api` already running on port 8000 (see `apps/api/README.md`):

```bash
npm run dev
```

Open http://localhost:3000.

## Pages

- `/` — two-column explorer on desktop (sticky Wizard + Search panel, results
  grid), stacked on mobile. Dropdown options come from `GET /facets`, so a new
  form factor or price tier appears as soon as it is indexed.
- `/parts/[id]` — server-rendered part page with its own `<title>`/description
  (`generateMetadata`), inheritance chain (board → module → SoC), grouped specs
  from the record's frontmatter, prose, notes, sources with verified dates, and
  related parts on the same SoC. If the API is unreachable from the server it
  falls back to client-side fetching.
- `/compare?ids=a,b,c` — filterable picker grouped by type/brand, up to 6 parts,
  differing rows highlighted; the selection lives in the URL so it is shareable.
- `/sitemap.xml`, `/robots.txt`, `/icon.svg` — generated.

Header: theme toggle (light/dark/system via `next-themes`) and A−/A+ text size
(persisted in `localStorage`, applied before first paint). Footer: why the
project exists, contribute links (CONTRIBUTING, Discussions, Issues, AGENTS.md),
data/code licenses.

## Analytics

Google Analytics 4 via `@next/third-parties/google` (`<GoogleAnalytics>` in
`app/layout.tsx`). All interactions go through `lib/analytics.ts#track()` with
bounded parameters. Free-form search text, prompts, and full URLs are omitted;
their lengths may be sent instead. Exact public model tokens matching the
reviewed formats in `lib/analytics-params.ts` are the sole exception: on
`search_submit` and `search_empty`, the token is emitted as GA4 `q` for Jr's
existing `customEvent:q` demand query. This intentionally gives Jr only partial
first-party term coverage; GSC supplies unconstrained search terms. Set localStorage
`esp-atlas:analytics-disabled` to `1` before loading to opt out. **Our own visits:** open any page once with
`?internal=1` (`?internal=0` undoes it); that browser then tags every hit, the automatic `page_view`
included, with `internal=1` (`lib/analytics-boot.ts`), so usage reports can leave the maintainers out.
Events:

| Event | Params |
|---|---|
| `wizard_submit` / `wizard_results` / `wizard_empty` / `wizard_error` | `attempt_id, surface, outcome, latency_ms, form, budget, radio, band, type, ieee802154, usb_native, needs_count, result_count, status` |
| `search_submit` / `search_results` / `search_empty` / `search_error` | `attempt_id, surface, outcome, latency_ms, q_length, q (eligible public model token only on submit/empty), type, radio, band, form, protocol, filters_length, filter_count, has_query, result_count, status` |
| `intent_submit` / `intent_result` / `intent_error` | `attempt_id, surface, outcome, q_length, kind, stage, fallback, latency_ms` |
| `guide_submit` / `guide_result` / `guide_error` | `attempt_id, surface, kind, outcome, status, fallback, latency_ms` |
| `preset_click`, `relax_filter` | `preset` (compare page) · `removed_key` |
| `example_click` | `example, kind (firmware\|needs)` — a generated home example chip |
| `result_click` | `part_id, part_type, origin (wizard\|search\|related\|compare\|browse\|brand), position` |
| `part_view`, `chain_click` | `part_id, part_type, brand, soc_ref` · `from_id, to_id, relation` |
| `compare_add` / `compare_remove` / `compare_view` / `compare_filter` | `part_id, selected_count` · `part_ids, count` · `q_length, type` |
| `help_tip_open`, `advanced_filters_toggle` | `field` · `panel, open` |
| `theme_change`, `font_size_change` | `theme` · `scale, direction` |
| `outbound_click` | `link_type (source\|github_edit\|github_view\|github_repo\|contributing\|agents\|issues\|new_issue\|discussions\|license\|data_folder\|llms_txt\|api_docs), host, part_id?, field?` |
| `buy_click` | `part_id, host (the store's own host), vendor, kind (maker-store\|distributor), affiliate` — SPEC-monetization.md §2 |
| `donate_click` | `link_type (github_sponsors\|kofi), surface (footer\|firmware)` — SPEC-monetization.md §3 |
| `newsletter_cta_click` | `part_id?, surface (board\|firmware)` — the top CTA that jumps to the form (SPEC-monetization.md §4) |
| `newsletter_shown`, `newsletter_signup`, `newsletter_confirmed` | `part_id?, surface (board\|firmware)` · `part_id, surface` · `part_id` — SPEC-monetization.md §4; never the address |
| `firmware_search` | `has_query, filters (how many), sort, result_count` — once per searched or filtered `/firmware` list shown; never the words typed |
| `flash_help_shown`, `flash_retry` | `recipe_id, trigger (no_port\|not_started)` · `recipe_id` — the flash rail's inline connect troubleshooter after the port picker closed empty or the dialog closed unstarted, and its Try again (plans/2026-12-31-flash-noport) |
| `api_error`, `not_found` | `endpoint, status` · `path` |
| `atlas_lens_select`, `atlas_inspect`, `atlas_recipe_inspect`, `atlas_handoff`, `atlas_search`, `atlas_lookup`, `atlas_error` | `lens` · `record_id, record_type, lens` · `recipe_id, tier, lens` · `record_id, record_type` · `q_length` · `lens, q_length, result_count, outcome` · `stage, outcome, lens` |

`attempt_id` is generated anew for each submitted action and sent only with its
related events; it is not stored in a browser cookie or local storage. An intent
fallback and its search or guide events reuse the same ID; no prompt text or URL
is placed in it. Keep `attempt_id`
unregistered in standard GA4 reports: its unique values are high cardinality
and can cause rows to be condensed into `(other)` ([GA4 cardinality guidance](https://support.google.com/analytics/answer/12226705)).
Use it only where raw event parameters are available, such as a configured
event export or DebugView; do not infer joined attempts from aggregate reports.

The tag sends an initial `page_view`. SPA page views depend on GA4 Enhanced
Measurement's "page changes based on browser history events" setting; verify
that setting in the web stream before interpreting page view totals. GA can
also collect `page_location` with a `?q=` search term. Configure web-stream
query-parameter redaction for `q` and verify its effect in DebugView before
using query-bearing pages for analytics. See Google's [page view](https://developers.google.com/analytics/devguides/collection/ga4/views?technology=websites)
and [redaction](https://support.google.com/analytics/answer/13544947) documentation.
Custom parameters are only reportable after you register them in GA4 Admin → Custom definitions
(registration is not retroactive). **Registered, read back from the Admin API on 2026-11-18 (33 event
dimensions):** `band, brand, budget, direction, endpoint, field, filters, form, from_id, has_query, host,
ieee802154, link_type, needs, open, origin, panel, part_id, part_ids, part_type, path, preset, protocol, q,
radio, relation, removed_key, soc_ref, status, theme, to_id, type, usb_native`. **Collected but not yet
registered, so unreportable** (register these, event scope): `reason, recipe_id, method, outcome, surface,
kind, chip, overall, identified_by, lens, sort, example, internal, result, trigger` (48 of GA4's 50 slots;
`attempt_id` stays unregistered on purpose). Key events should be `outbound_click`, `result_click`,
`flash_connect`, `flash_outcome`, `verify_result`; event-data retention 14 months.

## Layout

- `lib/api.ts` — typed browser client for `/health /search /wizard /parts /parts/{id} /facets`, no logic
- `lib/api-server.ts` — server-side fetch (absolute URL resolution, 3 s timeout, 1 h cache) for SSR + sitemap
- `lib/readme.ts`, `components/firmware/FirmwareReadme.tsx` — optional upstream README fetch capped at 3 s and 256 KiB; the server streams firmware identity and recipes before this section resolves. Audited upstream links that still return 404 use a verified alternative or display as plain text.
- `lib/analytics.ts`, `lib/site.ts`, `lib/github.ts`, `lib/format.ts`, `lib/frontmatter.ts` — analytics wrapper, constants, GitHub URLs, display formatting, safe frontmatter readers
- `components/HomeView.tsx` — owns explorer state; `WizardForm`, `SearchBox` are controlled forms; `ResultsPanel` renders results/empty/presets; `PartResultCard` is the shared card
- `components/part/*` — part page pieces (`PartDetailView` is shared by the server page and the client fallback)
- `components/compare/*` — picker, table, URL-synced view
- `components/HelpTip*.tsx` — one open tip at a time; outside click / Escape / another tip closes it
- `components/SiteHeader.tsx`, `HeaderControls.tsx`, `SiteFooter.tsx`, `TrackedLink.tsx`

## Test

```bash
npx tsc --noEmit
npm run lint
npm run build
```

No frontend unit tests — all ranking/filtering logic lives in `esp_atlas_core` /
`esp-atlas-api` and is covered there. Smoke-test in a browser at ~390px and
≥1024px against a live API (wizard, search, part page, compare, theme, text size).
