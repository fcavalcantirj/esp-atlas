// The hardware lab's badge (docs/handovers/2026-11-30-jr-hardware-lab, S4). Owner's copy, exactly:
// "REAL TESTED BY ATLAS JR". Shown only on a recipe whose `tested` says the lab booted THIS version (status boots,
// via lab) and only when that fact carries its two cited sources (sources[] rows whose url IS the asset and the log),
// the same cite-or-omit rule esp_atlas_core.validate and scripts/check_lab.py enforce. `boots` means booted, never
// "works": the text names the version, the board and the date, and links the boot log.

export const LAB_BADGE_TEXT = "REAL TESTED BY ATLAS JR";
const LOG_URL = /^https:\/\/raw\.githubusercontent\.com\/fcavalcantirj\/esp-atlas\/[0-9a-f]{40}\/docs\/lab\//;

export interface RecipeTested {
  status: string;
  via: string;
  as_of: string;
  version: string;
  asset_url: string;
  sha256: string;
  offset: string;
  board_serial: string;
  log_url: string;
  capture_seconds: number;
  resets: number;
  // A composed result: the app was tested inside this parking image (SPEC-coverage-verification.md, 2026-12-14).
  installed_with?: { url: string; sha256: string } | null;
}

interface Cited {
  field: string;
  url: string;
}

export interface LabBadge {
  text: string;
  detail: string;
  href: string;
  label: string;
}

export function labBadge(
  recipe: { board: string; tested?: RecipeTested | null; sources: Cited[] },
  boardName: string,
): LabBadge | null {
  const t = recipe.tested;
  if (!t || t.status !== "boots" || t.via !== "lab" || !LOG_URL.test(t.log_url)) return null;
  if (t.installed_with) return null; // a composed result: the label's "own serial capture" may not be what decided it
  const cited = (field: string, url: string) => recipe.sources.some((s) => s.field === field && s.url === url);
  if (!cited("tested.asset_url", t.asset_url) || !cited("tested.log_url", t.log_url)) return null;
  return {
    text: LAB_BADGE_TEXT,
    detail: `v${t.version} · ${boardName} · ${t.as_of}`,
    href: t.log_url,
    label: `Real tested by Atlas Jr: version ${t.version} booted on ${boardName} on ${t.as_of}, in the lab's own serial capture. Open the boot log.`,
  };
}
