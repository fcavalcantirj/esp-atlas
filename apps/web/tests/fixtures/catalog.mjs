// Synthetic UI fixtures, not catalog assertions. Enough rows to cross every reveal boundary.
export const firmware = Array.from({ length: 49 }, (_, i) => ({
  id: `fixture-${String(i).padStart(2, "0")}`, type: "firmware",
  name: i < 2 ? "Equal name" : `Project ${String(i).padStart(2, "0")}`,
  url: "https://example.com/fixture", category: "multi", maintainer: null, license: null,
  capabilities: [], socs: ["esp32"], sources: [], distribution: [], manifest_url: null,
  popularity: { stars: i === 48 ? null : Math.floor((48 - i) / 2), forks: i === 48 ? null : i, as_of: "2026-09-20", ...(i === 0 ? { github_as_of: "2026-11-06T17:00:00Z", downloads_as_of: "2026-10-01" } : {}) },
  boards: i % 7,
}));
// The fixture API owns ordering, as the real API does. Browser tests compare the full output.
export function orderedFirmware(sort = "popularity") {
  const name = (a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id);
  const metric = (a, b, field) => (b.popularity[field] ?? -1) - (a.popularity[field] ?? -1);
  const stars = (a, b) => metric(a, b, "stars") || metric(a, b, "forks") || name(a, b);
  return [...firmware].sort(sort === "name" ? name : sort === "name-desc" ? (a, b) => -name(a, b)
    : sort === "forks" ? (a, b) => metric(a, b, "forks") || stars(a, b)
    : sort === "boards" ? (a, b) => b.boards - a.boards || stars(a, b) : stars);
}
export const board = { id: "fixture-board", name: "Fixture board", type: "board", vendor_or_brand: "fixture",
  brand_name: "Fixture", sources: [], score: 1, reasons: [], soc_ref: "esp32", _path: "fixture" };
export const guide = { firmware: "cardputer-iss-tracker", firmware_name: "Satellite/ISS Tracker",
  summary: "Recorded recipe evidence only.", requires: [], not_required: [], requirements: [],
  boards: [{ board_id: "fixture-board", board_name: "Fixture board", fit: "unconfirmed", status: "unverified",
    reasons: [], particularities: [], requires: [], not_required: [], sources: [] }],
  flash_next: [], citations: [], grounded: true };
export const intent = { kind: "firmware", firmware: "cardputer-iss-tracker", firmware_name: "Satellite/ISS Tracker",
  filters: {}, understood: [], unmapped: [], boards: [], board_reasons: [], cached: true };
export const build = { goal: "a fixture project", needs: [], firmware: null, boards: [], note: "No matching recipe is recorded." };
// The board page behind the flash-outcome browser test: one in-browser (release-bin) recipe on fixture-board, and the
// manifest the API would generate for it. Synthetic; nothing is ever written to a device (Web Serial is faked).
export const boardDetail = { ...board, frontmatter: {}, body: "", chain: { soc: null, module: null }, related: [], faq: [] };
export const flashRecipe = { id: "fixture-board__fixture-00", type: "recipe", board: "fixture-board", firmware: "fixture-00",
  status: "known-good", chip_family: "esp32", firmware_version: null, verified_by: null, verified_at: null, notes: null, sources: [],
  flash: { method: "release-bin", manifest_url: null, bin_url: "https://example.com/fixture.bin", offset: "0x0", env: null, partition: null } };
export const flashManifest = { name: "Fixture firmware", version: "1.0.0", new_install_prompt_erase: false,
  builds: [{ chipFamily: "ESP32", parts: [{ path: "https://example.com/fixture.bin", offset: 0 }] }] };
// Board pages behind the same-chip sibling test (site-360 leftovers S4): fixture-board-lonely has no recipe and shares
// fixture-board's chip (esp32), which has one; fixture-board-alone is the only board on its chip.
export const boardLonely = { ...boardDetail, id: "fixture-board-lonely", name: "Fixture board lonely", soc_ref: "esp32" };
export const boardAlone = { ...boardDetail, id: "fixture-board-alone", name: "Fixture board alone", soc_ref: "esp32-h2" };
// Board pages behind the getting-started link test (site-360 leftovers S3): one cites `getting_started`, one carries the
// field with no source row for it (cite-or-omit: nothing renders), and fixture-board has no such field.
export const GETTING_STARTED_URL = "https://example.com/fixture-getting-started";
export const boardWithGuide = { ...boardDetail, id: "fixture-board-guide", name: "Fixture board guide",
  frontmatter: { getting_started: GETTING_STARTED_URL },
  sources: [{ field: "getting_started", url: GETTING_STARTED_URL, verified: "2026-11-28" }] };
export const boardUncitedGuide = { ...boardDetail, id: "fixture-board-uncited", name: "Fixture board uncited",
  frontmatter: { getting_started: GETTING_STARTED_URL }, sources: [{ field: "*", url: "https://example.com", verified: "2026-11-28" }] };
// The hardware lab's badge (2026-11-30, S4): fixture-board-lab's recipe carries a cited `tested: boots` from the lab.
export const LAB_ASSET = "https://github.com/o/fixture-00/releases/download/1.9.0/fixture-00-board.bin";
export const LAB_LOG = `https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/${"a".repeat(40)}/docs/lab/fixture-board-lab/fixture-board-lab__fixture-00/20261201T000000Z.log`;
export const boardLab = { ...boardDetail, id: "fixture-board-lab", name: "Fixture board lab" };
export const labRecipe = { ...flashRecipe, id: "fixture-board-lab__fixture-00", board: "fixture-board-lab", status: "unverified",
  flash: { ...flashRecipe.flash, bin_url: LAB_ASSET },
  tested: { status: "boots", via: "lab", as_of: "2026-12-01", version: "1.9.0", asset_url: LAB_ASSET, sha256: "3".repeat(64),
            offset: "0x0", board_serial: "70:AF:09:DF:B4:FC", log_url: LAB_LOG, capture_seconds: 30, resets: 1 },
  sources: [{ field: "tested.asset_url", url: LAB_ASSET, verified: "2026-12-01" },
            { field: "tested.log_url", url: LAB_LOG, verified: "2026-12-01" }] };

// Where to buy (SPEC-monetization.md §2), synthetic: one store with an affiliate variable set by the Playwright config
// (AFFILIATE_EXAMPLE_COM) and one without, so both the labelled and the plain link render.
export const buyFixtureBoard = { board: "fixture-board", entries: [
  { vendor: "Fixture Maker", url: "https://shop.example.com/products/fixture-board", kind: "maker-store",
    proof: "cited-product-page", evidence: { cited_url: "https://shop.example.com/products/fixture-board" }, verified: "2026-11-30" },
  { vendor: "Other Maker", url: "https://store.example.org/p/fixture-board", kind: "maker-store",
    proof: "doc-sku", evidence: { cited_url: "https://docs.example.org/fixture-board", sku: "FX1" }, verified: "2026-11-30" },
] };

