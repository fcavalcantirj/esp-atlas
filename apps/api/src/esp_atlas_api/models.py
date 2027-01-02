"""Pydantic response/request models for the esp-atlas API.

Field names mirror the records esp_atlas_core.search/wizard already return —
this module only shapes them for HTTP, it adds no business logic.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field

PartType = Literal["soc", "module", "board"]
BudgetTier = Literal["cheap", "medium", "expensive"]


class HealthResponse(BaseModel):
    status: str
    count: int


class DownloadMode(BaseModel):
    """How to enter Firmware Download mode for a board (board.md `download_mode`).
    'auto' -- the USB-serial bridge toggles EN/IO0 itself; 'manual' -- `steps`
    is the exact button sequence. See SPEC-first-flash.md P0."""

    mode: str
    steps: Optional[str] = None
    note: Optional[str] = None


class BootBoard(BaseModel):
    """One board's cited flash-mode data, for the /debug connect troubleshooter."""

    id: str
    name: str
    download_mode: DownloadMode
    usb_serial: Optional[str] = None
    # Cited first-flash gotchas (board.md `first_flash_notes`), e.g. a power jumper that must be fitted.
    first_flash_notes: list[str] = []


ComponentStatus = Literal["ok", "warn", "down"]
OverallStatus = Literal["operational", "degraded", "down"]


class StatusComponent(BaseModel):
    """One GET /status component -- see esp_atlas_core.status. Only Deploy
    carries `revision` (the full deployed SHA or null); the route serializes
    with exclude_unset so the other components never grow the key."""

    name: str
    status: ComponentStatus
    detail: str
    revision: Optional[str] = None


class StatusResponse(BaseModel):
    """GET /status -- INTERFACE-SPEC.md. Always 200, never leaves a component
    out: a failing probe reports as warn/down, it never crashes the response."""

    status: OverallStatus
    generated_at: str
    components: list[StatusComponent]


class SourceEntry(BaseModel):
    field: str
    url: str
    verified: str


class Record(BaseModel):
    id: str
    type: str
    name: str
    vendor_or_brand: str
    brand_name: str
    brand_url: Optional[str] = None
    wifi_standard: Optional[str] = None
    wifi_bands: Optional[str] = None
    ble_version: Optional[str] = None
    bt_classic: Optional[bool] = None
    ieee802154: Optional[bool] = None
    ieee802154_protocols: Optional[str] = None
    form_factor: Optional[str] = None
    price_tier: Optional[str] = None
    soc_ref: Optional[str] = None
    module_ref: Optional[str] = None
    usb_native: Optional[bool] = None
    flash_mb: Optional[float] = None
    psram_mb: Optional[float] = None
    path: str = Field(alias="_path")
    sources: list[SourceEntry] = []

    model_config = {"populate_by_name": True}


class WizardRecord(Record):
    score: int
    reasons: list[str]


class Chain(BaseModel):
    soc: Optional[Record] = None
    module: Optional[Record] = None


class FaqItem(BaseModel):
    """One grounded Q&A pair — see esp_atlas_core.faq. Only ever populated for
    type=="soc" parts; every claim behind `answer` has already passed the
    faq_grounding build-time guard before this response is built."""

    id: str
    question: str
    answer: str


class PartDetail(Record):
    """One part with everything a detail page needs — see esp_atlas_core.search.get_part."""

    frontmatter: dict
    body: str
    chain: Chain
    related: list[Record] = []
    faq: list[FaqItem] = []


class Facet(BaseModel):
    value: str
    count: int


class BrandFacet(Facet):
    """A vendor_or_brand facet entry, enriched with its editorial display name —
    see esp_atlas_core.facets. `display_name` falls back to `value` (the slug)
    when data/brands/<value>/ has no brand.md."""

    display_name: str
    url: Optional[str] = None


class NumericFacet(BaseModel):
    """A minimum-capability tier (e.g. psram_min/flash_min): `count` is how many
    parts clear that floor, not how many equal it — see esp_atlas_core.facets."""

    value: int
    count: int


class FacetsResponse(BaseModel):
    type: list[Facet]
    vendor_or_brand: list[BrandFacet]
    form_factor: list[Facet]
    wifi_standard: list[Facet]
    price_tier: list[Facet]
    soc_ref: list[Facet]
    wifi_bands: list[Facet]
    ieee802154_protocols: list[Facet]
    psram_min: list[NumericFacet]
    flash_min: list[NumericFacet]


class Brand(BaseModel):
    slug: str
    name: str
    url: Optional[str] = None


class BrandPageResponse(BaseModel):
    """GET /brands/{slug}: the brand's own identity plus every part from it."""

    brand: Brand
    results: list[Record]


class SearchResponse(BaseModel):
    results: list[Record]


class VersionedSearchResponse(SearchResponse):
    """GET /search binds its result IDs to the serving deployment revision."""

    revision: Optional[str]


class WizardResponse(BaseModel):
    results: list[WizardRecord]


class WizardNeeds(BaseModel):
    protocol: Optional[str] = None
    soc: Optional[str] = None
    battery: Optional[bool] = None
    radio: Optional[str] = None
    band: Optional[float] = None
    ble: Optional[bool] = None
    bt_classic: Optional[bool] = None
    usb_native: Optional[bool] = None
    ieee802154: Optional[bool] = None
    form: Optional[str] = None
    type: Optional[PartType] = None
    budget: Optional[BudgetTier] = None
    psram_min: Optional[int] = None
    flash_min: Optional[int] = None

    model_config = {"extra": "forbid"}


class WizardRequest(BaseModel):
    needs: WizardNeeds = WizardNeeds()


ExampleKind = Literal["firmware", "needs"]
ExampleGroup = Literal["run-firmware", "build-project", "just-show-me"]


class FirmwareLogo(BaseModel):
    """A firmware's cited mark (data/firmware/<id>/firmware.md `logo`, jr/firmware_logo.py): a repository image pinned
    to a commit, an allowlisted website image with its sha256, or the README H1's emoji. Absent = a monogram."""

    kind: str
    url: Optional[str] = None
    sha: Optional[str] = None
    emoji: Optional[str] = None
    sha256: Optional[str] = None
    fetched: Optional[str] = None


class ExampleRecord(BaseModel):
    """A generated home example — a computed projection of the dataset, never a
    stored entity (the `example` data entity is SPEC-discovery's G2, unspecced).
    See esp_atlas_core.examples. kind="firmware" carries `firmware` (a firmware
    id whose page lists the boards it runs on); kind="needs" carries `needs` (a
    saved wizard query). Every record resolves to >=1 result by construction.
    """

    id: str
    label: str
    kind: ExampleKind
    group: ExampleGroup
    #: What the firmware is, derived from its category + capabilities. Absent on
    #: needs-examples, whose query already says what they select for.
    description: Optional[str] = None
    firmware: Optional[str] = None
    #: The firmware's own name (the home card's title); absent on needs-examples.
    name: Optional[str] = None
    needs: Optional[WizardNeeds] = None
    count: int
    #: A firmware-kind example's popularity, carried through from its
    #: firmware's own `popularity` (esp_atlas_core.firmware) so the home grid
    #: can show stars/forks without a second request. Absent on needs-examples.
    stars: Optional[int] = None
    forks: Optional[int] = None
    github_as_of: Optional[str] = None
    as_of: Optional[str] = None
    origin: Optional[str] = None
    snapshot_version: Optional[str] = None
    stale: Optional[bool] = None
    #: The firmware's cited `logo`, carried through like `stars` so the home card draws its mark.
    logo: Optional[FirmwareLogo] = None


class ExamplesResponse(BaseModel):
    results: list[ExampleRecord]


class IntentRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)

    model_config = {"extra": "forbid"}


class FirmwareRequirement(BaseModel):
    """One `requires` entry from data/firmware/<id>/firmware.md -- the author's
    own verbatim rationale for why a firmware needs a capability. `board_signal`
    names the structured board field esp_atlas_core.run_guide checks to state
    met/unmet for a given board, or is None when the capability can't be proven
    or disproven from any board's structured record (e.g. sub-GHz, NFC, IR)."""

    capability: str
    why: Optional[str] = None
    board_signal: Optional[str] = None


class FirmwareNotRequired(BaseModel):
    """One `not_required` entry -- a capability the firmware explicitly does
    NOT need, taught regardless of what any one board happens to carry."""

    capability: str
    why: Optional[str] = None


class BoardReason(BaseModel):
    """Why one board runs a firmware -- the recipe's own cited justification
    (SPEC-wizard.md trust tiers), never invented prose. See
    esp_atlas_core.firmware.list_recipes / esp_atlas_core.intent.parse_intent."""

    board: str
    status: str
    chip_family: str
    sources: list[SourceEntry] = []
    reason: Optional[str] = None


class IntentResponse(BaseModel):
    """What the intent box understood, and what it could not.

    `kind` is "firmware" (the query named one — answer from the recipe graph),
    "filters" (mapped onto at least one real field), "unmapped" (Groq
    understood the goal but the atlas has no board field for it — say so, and
    offer to narrow by what it CAN filter), or "unreadable" (the model
    returned nothing at all — say so plainly rather than dumping a keyword
    search under an AI-looking prompt).
    """

    kind: Literal["firmware", "filters", "unmapped", "unreadable"]
    filters: WizardNeeds = WizardNeeds()
    understood: list[str] = []
    unmapped: list[str] = []
    firmware: Optional[str] = None
    firmware_name: Optional[str] = None
    #: What the firmware is, derived server-side from its category + capabilities
    #: (esp_atlas_core.examples.describe_firmware) -- data only, never generated prose.
    firmware_description: Optional[str] = None
    boards: list[str] = []
    #: Per-board cited justification, parallel to `boards` -- see BoardReason.
    board_reasons: list[BoardReason] = []
    #: The firmware's own declared requirement-rationale (data/firmware/<id>/
    #: firmware.md `requires`/`not_required`), only populated for kind=="firmware".
    requires: list[FirmwareRequirement] = []
    not_required: list[FirmwareNotRequired] = []
    cached: bool = False


class BuildGuideRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)

    model_config = {"extra": "forbid"}


class BuildGuideFirmware(BaseModel):
    """The single firmware `build_guide` picked, constrained to the real
    catalog -- see esp_atlas_core.build_guide. `why` is the only LLM-authored
    field on the whole response; everything else is deterministic."""

    id: str
    name: str
    why: str


class BuildGuideBoard(BaseModel):
    """One recommended board -- NEVER chosen by the model (see
    esp_atlas_core.build_guide module docstring): either from the matched
    firmware's own recipe graph, or cheap Wi-Fi boards from the catalog when
    no firmware fits. `why` is built from this board's own real columns."""

    board_id: str
    board_name: str
    why: str


class BuildGuideResponse(BaseModel):
    """POST /build -- the grounded "here's what you need" answer for a project
    goal (SPEC-build-guide.md). `firmware` is null only when nothing in the
    catalog fits the goal; `boards` is still populated in that case (cheap
    Wi-Fi boards). Always 200 -- never raises for a down/rate-limited/garbage
    model, same contract as GET /run/{firmware_id}."""

    goal: str
    needs: list[str] = []
    firmware: Optional[BuildGuideFirmware] = None
    boards: list[BuildGuideBoard] = []
    add_ons: list[str] = []
    note: Optional[str] = None


class ClarifyRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    answers: Optional[dict[str, str]] = None

    model_config = {"extra": "forbid"}


class ClarifyOption(BaseModel):
    """One choice for a clarifying question -- `needs` is a code-defined delta
    from the fixed dimension catalog (SPEC-clarify.md §3), never LLM prose."""

    label: str
    value: str
    needs: dict = {}


class ClarifyQuestion(BaseModel):
    """One clarifying question -- `id` is a fixed dimension id from
    esp_atlas_core.clarify._CATALOG; Groq may pick and order these ids but
    never author the prompt or options themselves."""

    id: str
    prompt: str
    options: list[ClarifyOption] = []


class ClarifyAnsweredContext(BaseModel):
    needs: dict = {}
    firmware_hint: Optional[str] = None


class ClarifyResponse(BaseModel):
    """POST /clarify -- SPEC-clarify.md. `confident` gates whether `questions`
    is populated: True means the goal (plus any answers already folded in)
    is answerable outright, so `questions` is empty; False means 1-3 grounded
    questions from the fixed catalog are returned instead. Always 200 --
    the confidence gate is deterministic and question selection degrades to
    a fixed default order rather than ever raising."""

    confident: bool
    confidence: float
    questions: list[ClarifyQuestion] = []
    answered_context: ClarifyAnsweredContext = ClarifyAnsweredContext()


class ValidateRequest(BaseModel):
    markdown: Optional[str] = None
    kind: Optional[PartType] = None
    frontmatter: Optional[dict] = None

    model_config = {"extra": "forbid"}


class ValidateResponse(BaseModel):
    ok: bool
    errors: list[str]
    kind: Optional[str] = None


class Popularity(BaseModel):
    """A firmware's cited popularity (data/firmware/<id>/firmware.md `popularity`),
    with independent observation dates for GitHub, launcher and homepage signals."""

    stars: Optional[int] = None
    forks: Optional[int] = None
    downloads: Optional[int] = None
    editorial_home: Optional[str] = None
    github_repo_id: Optional[int] = None
    github_as_of: Optional[str] = None
    downloads_as_of: Optional[str] = None
    editorial_home_as_of: Optional[str] = None
    as_of: Optional[str] = None
    origin: Optional[str] = None
    snapshot_version: Optional[str] = None
    stale: Optional[bool] = None


class FirmwareRecord(BaseModel):
    """A firmware record straight from data/firmware/<id>/firmware.md — see
    esp_atlas_core.firmware. First-class like a brand: never in /search, /wizard,
    or the parts index."""

    id: str
    type: str
    name: str
    url: str
    category: str
    maintainer: Optional[str] = None
    license: Optional[str] = None
    distribution: list[str] = []
    manifest_url: Optional[str] = None
    capabilities: list[str] = []
    benefits_from: list[str] = []
    requires: list[FirmwareRequirement] = []
    not_required: list[FirmwareNotRequired] = []
    socs: list[str]
    sources: list[SourceEntry]
    popularity: Optional[Popularity] = None
    #: Recipe count for this firmware (SPEC-firmware-ordering.md §4.A) -- projected by
    #: esp_atlas_core.firmware.list_firmware(), never authored in frontmatter.
    boards: int = 0
    #: Grounded English synopsis + source language (jr/groq_enrich.py enrich_readme()), cited via
    #: a `field: summary` sources[] entry -- see data/firmware/<id>/firmware.md `summary`/`readme_lang`.
    summary: Optional[str] = None
    readme_lang: Optional[str] = None
    #: OPTIONAL per-record SERP title override, authored (not grounded/cited) --
    #: see data/firmware/<id>/firmware.md `seo_title` and apps/web/lib/format.ts
    #: firmwareMetaTitle(). Absent for every firmware except the rare high-demand
    #: page where the generic flash-guide formula buries the identity.
    seo_title: Optional[str] = None
    #: The cited mark (jr/firmware_logo.py); absent = a monogram on the home card.
    logo: Optional[FirmwareLogo] = None
    #: The cached English translation from data/firmware/<id>/readme.en.md, read straight off
    #: disk by the API when that file exists -- never stored in frontmatter (see
    #: esp_atlas_api.main._with_readme_en). None when readme_lang is already "en" or absent.
    readme_en: Optional[str] = None


class FirmwareListResponse(BaseModel):
    results: list[FirmwareRecord]
    total: int


class FirmwareSearchResponse(FirmwareListResponse):
    """SPEC-firmware-search.md §2: a searched or filtered list. The bare list stays FirmwareListResponse, so
    its body is what it was."""
    catalog_total: int


class FacetOption(BaseModel):
    id: str
    count: int
    name: Optional[str] = None


class FirmwareFacetsResponse(BaseModel):
    boards: list[FacetOption]
    socs: list[FacetOption]
    categories: list[FacetOption]
    capabilities: list[FacetOption]
    catalog_total: int


class RecipeFlash(BaseModel):
    method: Optional[str] = None
    manifest_url: Optional[str] = None
    bin_url: Optional[str] = None
    offset: Optional[str] = None
    env: Optional[str] = None
    partition: Optional[str] = None


class RecipeClaimRepo(BaseModel):
    slug: str
    id: int


class RecipeClaim(BaseModel):
    """A build-target recipe's configuration fact (Jr redesign plan, 2026-11-22): at commit `sha`, PlatformIO
    `platformio_version` resolves env `env` of `repo` to the board option `board_id`. The page names the commit
    and env from here; scripts/check_claims.py re-proves the whole block."""

    kind: str
    repo: RecipeClaimRepo
    sha: str
    env: str
    board_id: str
    platformio_version: str


class RecipeInstalledWith(BaseModel):
    """The parking image a composed result was tested inside (`tested.installed_with`; SPEC-coverage-verification.md,
    amendment 2026-12-14): the app was flashed as `parking[0:offset] + app` at 0x0."""

    url: str
    sha256: str


class RecipeTested(BaseModel):
    """The hardware lab's cited fact (jr/lab, schema/recipe.schema.json `tested`): this exact release asset booted
    (`boots`) or boot-looped (`broken`) on the listed board `board_serial`; `log_url` is the immutable capture.
    `installed_with` names the parking image of a composed result, None for a merged one."""

    status: str
    via: str
    as_of: str
    version: str
    asset_url: str
    sha256: str
    offset: str
    board_serial: str
    log_url: str
    capture_seconds: int
    resets: int
    installed_with: Optional[RecipeInstalledWith] = None


class RecipeRecord(BaseModel):
    """A recipe record straight from data/recipes/<id>/recipe.md — see
    esp_atlas_core.firmware. First-class like a brand: never in /search, /wizard,
    or the parts index. `chip_family` always equals the referenced board's soc."""

    id: str
    type: str
    board: str
    firmware: str
    status: str
    chip_family: str
    firmware_version: Optional[str] = None
    flash: Optional[RecipeFlash] = None
    verified_by: Optional[str] = None
    verified_at: Optional[str] = None
    notes: Optional[str] = None
    sources: list[SourceEntry]
    #: present only on status "build-target"
    claim: Optional[RecipeClaim] = None
    #: the hardware lab's cited fact; the web shows "REAL TESTED BY ATLAS JR" only for a cited `boots`
    tested: Optional[RecipeTested] = None


class RecipeListResponse(BaseModel):
    results: list[RecipeRecord]


class RunGuideBoard(BaseModel):
    """One board's grounded, reasoned fit for a firmware -- see
    esp_atlas_core.run_guide. `reasons`, `particularities`, and `fit` are always
    deterministic, computed straight from this board's own real record; `note`
    is the only field an LLM ever contributes, and only after surviving the
    grounding validator (a hallucinated board, spec, or source is rejected
    outright, never sanitized into something safer)."""

    board_id: str
    board_name: str
    fit: str
    reasons: list[str] = []
    particularities: list[str] = []
    #: Grounded requirement-rationale teaching for THIS board -- each
    #: `requires` entry stated met/unmet against its real record (or named as
    #: unverifiable when `board_signal` is null); `not_required` is the same
    #: for every board of this firmware (see esp_atlas_core.run_guide).
    requires: list[str] = []
    not_required: list[str] = []
    status: Optional[str] = None
    chip_family: Optional[str] = None
    sources: list[SourceEntry] = []
    note: Optional[str] = None


class RunGuideFlashNext(BaseModel):
    board: str
    recipe_id: str
    manifest_url: str


class RunGuideConstraint(BaseModel):
    chip: str


class RunGuideExcludedBoard(BaseModel):
    board: str
    reason: str


class RunGuideResponse(BaseModel):
    """GET /run/{firmware_id} -- the grounded "why does this firmware run on
    these boards" answer. `grounded` is False only for an unknown/misspelled
    firmware id, in which case `summary` is the honest not-found message and
    every list is empty -- never a guess."""

    firmware: str
    firmware_name: Optional[str] = None
    summary: str
    requirements: list[str] = []
    #: The firmware's own declared requirement-rationale, verbatim from
    #: data/firmware/<id>/firmware.md -- see FirmwareRequirement/FirmwareNotRequired.
    #: Per-board grounded teaching (met/unmet) lives on each RunGuideBoard instead.
    requires: list[FirmwareRequirement] = []
    not_required: list[FirmwareNotRequired] = []
    boards: list[RunGuideBoard] = []
    flash_next: list[RunGuideFlashNext] = []
    citations: list[str] = []
    grounded: bool
    constraint: Optional[RunGuideConstraint] = None
    excluded_boards: list[RunGuideExcludedBoard] = []


class BuyEvidence(BaseModel):
    """How the resolver proved the store page is this exact product (SPEC-monetization.md §2)."""
    cited_url: str
    sku: Optional[str] = None
    column: Optional[str] = None


class BuyEntry(BaseModel):
    """One where-to-buy link: the maker's own store page for exactly this board (data/buy.json)."""
    vendor: str
    url: str
    kind: Literal["maker-store", "distributor"]
    proof: Literal["cited-product-page", "doc-table-column", "doc-sku"]
    evidence: BuyEvidence
    verified: str


class BuyResponse(BaseModel):
    board: str
    entries: list[BuyEntry] = []

