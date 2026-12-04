// Thin client over the esp-atlas API. No ranking/filtering logic lives here —
// this module only shapes requests/responses; the backend (esp_atlas_core) decides.
//
// Same-origin in production (the API is deployed as a Vercel function under
// /api, routed by apps/web/vercel.json) unless NEXT_PUBLIC_API_URL overrides
// it; local dev talks to the standalone uvicorn server on :8000.
import { assertBuildGuideResponse, assertIntentResponse, assertPartResults, assertRunGuideResponse } from "./home-response";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || (process.env.NODE_ENV === "production" ? "/api" : "http://localhost:8000");

export interface SourceEntry {
  field: string;
  url: string;
  verified: string;
}

export interface PartRecord {
  id: string;
  type: string;
  name: string;
  vendor_or_brand: string;
  brand_name: string;
  brand_url: string | null;
  wifi_standard: string | null;
  wifi_bands: string | null;
  ble_version: string | null;
  bt_classic: boolean | null;
  ieee802154: boolean | null;
  ieee802154_protocols: string | null;
  form_factor: string | null;
  price_tier: string | null;
  soc_ref: string | null;
  module_ref: string | null;
  usb_native: boolean | null;
  flash_mb: number | null;
  psram_mb: number | null;
  _path: string;
  sources: SourceEntry[];
}

export interface WizardRecord extends PartRecord {
  score: number;
  reasons: string[];
}

export interface Chain {
  soc: PartRecord | null;
  module: PartRecord | null;
}

/** One grounded Q&A pair (esp_atlas_core.faq) — only ever non-empty for type=="soc". */
export interface FaqItem {
  id: string;
  question: string;
  answer: string;
}

/** GET /parts/{id}: the flat record plus its own frontmatter, prose, parents and siblings. */
export interface PartDetail extends PartRecord {
  frontmatter: Record<string, unknown>;
  body: string;
  chain: Chain;
  related: PartRecord[];
  faq: FaqItem[];
}

export interface Facet {
  value: string;
  count: number;
}

/** A vendor_or_brand facet entry: `display_name` (and `url` when known) resolved
 * server-side from data/brands/<value>/brand.md, falling back to the slug. */
export interface BrandFacet extends Facet {
  display_name: string;
  url: string | null;
}

/** A minimum-capability tier (psram_min/flash_min): `count` is how many parts
 * clear that floor, not how many equal it. Only non-empty tiers are returned,
 * so the UI never offers a dead option. */
export interface NumericFacet {
  value: number;
  count: number;
}

export interface Facets {
  type: Facet[];
  vendor_or_brand: BrandFacet[];
  form_factor: Facet[];
  wifi_standard: Facet[];
  price_tier: Facet[];
  soc_ref: Facet[];
  wifi_bands: Facet[];
  ieee802154_protocols: Facet[];
  psram_min: NumericFacet[];
  flash_min: NumericFacet[];
}

export interface Brand {
  slug: string;
  name: string;
  url: string | null;
}

/** GET /brands/{slug}: the brand's own identity plus every part from it. */
export interface BrandPage {
  brand: Brand;
  results: PartRecord[];
}

/** GET /firmware, GET /firmware/{id}: a flashable project. First-class like a
 * brand — never in /search, /wizard, or the parts index. */
/** A firmware's cited popularity (data/firmware/<id>/firmware.md `popularity`),
 * sourced via a `sources` entry whose field is "popularity". */
export interface FirmwarePopularity {
  origin?: "runtime" | "catalog" | null;
  snapshot_version?: string | null;
  stale?: boolean | null;
  stars?: number | null;
  forks?: number | null;
  as_of?: string | null;
  github_as_of?: string | null;
  downloads_as_of?: string | null;
  editorial_home_as_of?: string | null;
}

export interface Firmware {
  id: string;
  type: string;
  name: string;
  url: string;
  category: string;
  maintainer: string | null;
  license: string | null;
  distribution: string[];
  manifest_url: string | null;
  capabilities: string[];
  socs: string[];
  sources: SourceEntry[];
  popularity?: FirmwarePopularity | null;
  /** Recipe count for this firmware (SPEC-firmware-ordering.md §4.A) -- how
   * many boards it has a recipe for, at any trust tier, projected server-side. */
  boards?: number;
  /** Groq-generated grounded one-liner, cached on the record. */
  summary?: string;
  /** Optional per-record SERP title override (data/firmware/<id>/firmware.md
   * `seo_title`) for a high-demand page where the generic flash-guide formula
   * buries the identity -- see firmwareMetaTitle in lib/format.ts. */
  seo_title?: string;
  /** README source language code (e.g. "en", "ja"), as detected during enrichment. */
  readme_lang?: string;
  /** Cached English translation of the README -- present only when readme_lang isn't English. */
  readme_en?: string;
}

export type RecipeStatus = "known-good" | "reported" | "declared" | "unverified" | "build-target" | "broken";

/** A build-target recipe's configuration fact (Jr redesign plan, 2026-11-22): at commit `sha`, PlatformIO
 * `platformio_version` resolves env `env` of `repo` to the board option `board_id`. Never a "runs on" claim. */
export interface RecipeClaim {
  kind: string;
  repo: { slug: string; id: number };
  sha: string;
  env: string;
  board_id: string;
  platformio_version: string;
}

import type { RecipeTested } from "./lab-badge";

export interface RecipeFlash {
  method: string | null;
  manifest_url: string | null;
  bin_url: string | null;
  offset: string | null;
  env: string | null;
  partition: string | null;
}

/** GET /recipes?board=&firmware=: one board × one firmware edge, the atomic
 * "what runs on what". `status` is a trust tier, see RecipeStatus. */
export interface Recipe {
  id: string;
  type: string;
  board: string;
  firmware: string;
  status: RecipeStatus | string;
  chip_family: string;
  firmware_version: string | null;
  flash: RecipeFlash | null;
  verified_by: string | null;
  verified_at: string | null;
  notes: string | null;
  sources: SourceEntry[];
  /** Present only on status "build-target". */
  claim?: RecipeClaim | null;
  /** The hardware lab's cited fact (jr/lab): this exact version booted on a listed board. lib/lab-badge.ts. */
  tested?: RecipeTested | null;
}

export type PartType = "soc" | "module" | "board";

export interface SearchFilters {
  q?: string;
  type?: PartType;
  radio?: string;
  band?: number;
  form?: string;
  protocol?: string;
  soc?: string;
  module?: string;
  brand?: string;
  ieee802154?: boolean;
  ble?: boolean;
  bt_classic?: boolean;
  usb_native?: boolean;
}

export interface WizardNeeds {
  protocol?: string;
  radio?: string;
  band?: number;
  battery?: boolean;
  ble?: boolean;
  bt_classic?: boolean;
  usb_native?: boolean;
  ieee802154?: boolean;
  form?: string;
  type?: PartType;
  budget?: string;
  psram_min?: number;
  flash_min?: number;
}

/** GET /examples: generated one-click starting points — a computed projection of
 * recipes + parts fields (SPEC-home-explorer §3b), regenerated with the data so
 * it can never go stale. Every entry resolves to >= 1 result (the G7 oracle).
 * kind "firmware" links to that firmware's page (the boards it runs on); kind
 * "needs" replays a saved wizard query. */
export type ExampleGroup = "run-firmware" | "build-project" | "just-show-me";

export interface FirmwareExample {
  origin?: "runtime" | "catalog" | null;
  snapshot_version?: string | null;
  stale?: boolean | null;
  id: string;
  label: string;
  kind: "firmware";
  group: ExampleGroup;
  /** What the firmware is, derived server-side from its category + capabilities. */
  description?: string;
  firmware: string;
  count: number;
  /** Carried through from the firmware's own `popularity` (SPEC-firmware-popularity.md §3.B). */
  stars?: number | null;
  forks?: number | null;
  as_of?: string | null;
  github_as_of?: string | null;
  /** The firmware's own name (the home card's title). */
  name?: string | null;
  /** The firmware's cited mark (jr/firmware_logo.py); the API sends it only with its `field: logo` source row. */
  logo?: FirmwareLogo | null;
}

/** A firmware's cited mark: a repository image pinned to a commit, an allowlisted website image, or an emoji. */
export interface FirmwareLogo {
  kind: "file" | "readme-image" | "site" | "emoji" | string;
  url?: string | null;
  emoji?: string | null;
  sha?: string | null;
  sha256?: string | null;
  fetched?: string | null;
}

export interface NeedsExample {
  id: string;
  label: string;
  kind: "needs";
  group: ExampleGroup;
  needs: WizardNeeds;
  count: number;
}

export type Example = FirmwareExample | NeedsExample;

/** Why one board runs a firmware -- the recipe's own cited justification,
 * parallel to IntentParse.boards. Never invented: status/chip_family/sources
 * come straight off the recipe frontmatter, `reason` off its markdown body. */
export interface BoardReason {
  board: string;
  status: RecipeStatus | string;
  chip_family: string;
  sources: SourceEntry[];
  reason?: string;
}

/** POST /intent: a plain-language goal mapped onto the wizard's own filters.
 * kind "firmware" means the query named one (answered from the recipe graph);
 * "filters" mapped onto at least one real field; "unmapped" means Groq
 * understood the goal but the atlas has no board field for it (say so, offer
 * clarifiers); "unreadable" means the model returned nothing at all -- say so
 * plainly rather than dumping a keyword search. */
export interface IntentParse {
  kind: "firmware" | "filters" | "unmapped" | "unreadable";
  filters: WizardNeeds;
  understood: string[];
  unmapped: string[];
  firmware?: string;
  firmware_name?: string;
  /** What the firmware is, derived server-side -- data only, never generated prose. */
  firmware_description?: string;
  boards: string[];
  board_reasons: BoardReason[];
  cached: boolean;
}

/** One `requires` entry from data/firmware/<id>/firmware.md -- the author's own
 * verbatim rationale for why a firmware needs a capability. `board_signal` names
 * the structured board field esp_atlas_core.run_guide checks to state met/unmet
 * for a given board, or is null when the capability can't be proven or disproven
 * from any board's structured record (e.g. sub-GHz, NFC, IR). */
export interface FirmwareRequirement {
  capability: string;
  why?: string | null;
  board_signal?: string | null;
}

/** One `not_required` entry -- a capability the firmware explicitly does NOT
 * need, taught regardless of what any one board happens to carry. */
export interface FirmwareNotRequired {
  capability: string;
  why?: string | null;
}

/** run_guide's per-board fit (esp_atlas_core.run_guide._fit_for): hard
 * requirements gate it, benefits refine it once hardware is fully met. */
export type RunGuideFit = "ideal" | "works" | "partial" | "unconfirmed" | string;

/** One board's grounded, reasoned fit for a firmware -- see esp_atlas_core.run_guide.
 * `reasons`, `particularities`, `requires` and `not_required` are always deterministic,
 * computed straight from this board's own real record; `note` is the only field an
 * LLM ever contributes, and only after surviving the grounding validator (a
 * hallucinated board, spec, or source is rejected outright, never sanitized). */
export interface RunGuideBoard {
  board_id: string;
  board_name: string;
  fit: RunGuideFit;
  reasons: string[];
  particularities: string[];
  /** Grounded requirement-rationale teaching for THIS board -- each `requires`
   * entry stated met/unmet against its real record, or named unverifiable. */
  requires: string[];
  not_required: string[];
  status?: RecipeStatus | string | null;
  chip_family?: string | null;
  sources: SourceEntry[];
  note?: string | null;
}

export interface RunGuideFlashNext {
  board: string;
  recipe_id: string;
  manifest_url: string;
}

export interface RunGuideConstraint {
  chip: string;
}

export interface RunGuideExcludedBoard {
  board: string;
  reason: string;
}

/** GET /run/{firmware_id} -- the grounded "why does this firmware run on these
 * boards" answer. `grounded` is False only for an unknown/misspelled firmware
 * id, in which case `summary` is the honest not-found message and every list
 * is empty -- never a guess. */
export interface RunGuideResponse {
  firmware: string;
  firmware_name?: string | null;
  summary: string;
  requirements: string[];
  /** The firmware's own declared requirement-rationale, verbatim from
   * data/firmware/<id>/firmware.md. Per-board grounded teaching (met/unmet)
   * lives on each RunGuideBoard instead. */
  requires: FirmwareRequirement[];
  not_required: FirmwareNotRequired[];
  boards: RunGuideBoard[];
  flash_next: RunGuideFlashNext[];
  citations: string[];
  grounded: boolean;
  constraint?: RunGuideConstraint | null;
  excluded_boards?: RunGuideExcludedBoard[];
}

/** The single firmware `build_guide` picked, constrained to the real catalog
 * -- see esp_atlas_core.build_guide. `why` is the only LLM-authored field on
 * the whole response; everything else is deterministic. */
export interface BuildGuideFirmware {
  id: string;
  name: string;
  why: string;
}

/** One recommended board -- NEVER chosen by the model: either from the
 * matched firmware's own recipe graph, or cheap Wi-Fi boards from the
 * catalog when no firmware fits. `why` is built from this board's own real
 * columns, never LLM prose. */
export interface BuildGuideBoard {
  board_id: string;
  board_name: string;
  why: string;
}

/** POST /build -- the grounded "here's what you need" answer for a project
 * goal that POST /intent correctly calls kind=="unmapped" (SPEC-build-guide.md).
 * `firmware` is null (may be absent -- response_model_exclude_none) only when
 * nothing in the catalog fits; `boards` is still populated in that case. */
export interface BuildGuide {
  goal: string;
  needs: string[];
  firmware?: BuildGuideFirmware | null;
  boards: BuildGuideBoard[];
  add_ons: string[];
  note?: string | null;
}

export class ApiError extends Error {
  status: number;
  endpoint: string;

  constructor(status: number, endpoint: string, detail: string) {
    super(`esp-atlas API ${status}: ${detail}`);
    this.name = "ApiError";
    this.status = status;
    this.endpoint = endpoint;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit, timeoutMs?: number): Promise<T> {
  const controller = timeoutMs ? new AbortController() : null;
  const timeout = controller ? setTimeout(() => controller.abort(), timeoutMs) : undefined;
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...init,
      ...(controller ? { signal: controller.signal } : {}),
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = body.detail ? JSON.stringify(body.detail) : detail;
      } catch {
        // response wasn't JSON — fall back to statusText
      }
      throw new ApiError(res.status, path.split("?")[0], detail);
    }
    return await res.json() as T;
  } catch (error) {
    if (controller?.signal.aborted) throw new Error("The request timed out. Please try again.");
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

const QUERY_TIMEOUT_MS = 20_000;

function buildQuery(filters: object): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export async function searchParts(filters: SearchFilters): Promise<{ results: PartRecord[] }> {
  const data = await apiFetch(`/search${buildQuery(filters)}`, undefined, QUERY_TIMEOUT_MS);
  assertPartResults(data);
  return data;
}

export async function runWizard(needs: WizardNeeds): Promise<{ results: WizardRecord[] }> {
  const data = await apiFetch<{ results: WizardRecord[] }>(`/wizard`, { method: "POST", body: JSON.stringify({ needs }) }, QUERY_TIMEOUT_MS);
  assertPartResults(data);
  return data;
}

export function listParts(): Promise<{ results: PartRecord[] }> {
  return apiFetch(`/parts`);
}

export function getPart(id: string): Promise<PartDetail> {
  return apiFetch(`/parts/${encodeURIComponent(id)}`);
}

export function getFacets(): Promise<Facets> {
  return apiFetch(`/facets`);
}

export function listFirmware(): Promise<{ results: Firmware[] }> {
  return apiFetch(`/firmware`);
}

export function getRecipesForBoard(boardId: string): Promise<{ results: Recipe[] }> {
  return apiFetch(`/recipes?board=${encodeURIComponent(boardId)}`);
}

export function getFirmware(id: string): Promise<Firmware> {
  return apiFetch(`/firmware/${encodeURIComponent(id)}`);
}

export function getRecipesForFirmware(firmwareId: string): Promise<{ results: Recipe[] }> {
  return apiFetch(`/recipes?firmware=${encodeURIComponent(firmwareId)}`);
}

export async function parseIntent(query: string): Promise<IntentParse> {
  const data = await apiFetch(`/intent`, { method: "POST", body: JSON.stringify({ query }) }, QUERY_TIMEOUT_MS);
  assertIntentResponse(data);
  return data;
}

export async function runGuide(firmwareId: string, constraints?: string): Promise<RunGuideResponse> {
  const qs = constraints ? `?constraints=${encodeURIComponent(constraints)}` : "";
  const data = await apiFetch(`/run/${encodeURIComponent(firmwareId)}${qs}`, undefined, QUERY_TIMEOUT_MS);
  assertRunGuideResponse(data, firmwareId);
  return data;
}

export async function buildGuide(query: string): Promise<BuildGuide> {
  const data = await apiFetch(`/build`, { method: "POST", body: JSON.stringify({ query }) }, QUERY_TIMEOUT_MS);
  assertBuildGuideResponse(data);
  return data;
}

export type ComponentStatus = "ok" | "warn" | "down";
export type OverallStatus = "operational" | "degraded" | "down";

export interface StatusComponent {
  name: string;
  status: ComponentStatus;
  detail: string;
  /** Deploy only: the full deployed commit SHA, or null (machine field, not rendered). */
  revision?: string | null;
}

export interface Status {
  status: OverallStatus;
  generated_at: string;
  components: StatusComponent[];
}

export function getStatus(): Promise<Status> {
  return apiFetch(`/status`);
}
