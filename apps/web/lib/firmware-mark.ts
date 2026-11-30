import type { FirmwareLogo } from "./api.ts";

// What a home card draws for a firmware (site-360 leftovers S2a/S2b). The `logo` is cited and validated upstream
// (scripts/validate.py, esp_atlas_core.examples sends it only with its source row); this only refuses anything that
// isn't a pinned repository image or an https site image, and falls back to a monogram of the name (no claim).
export type FirmwareMark =
  | { type: "image"; src: string; unoptimized: boolean; alt: string }
  | { type: "emoji"; text: string; label: string }
  | { type: "monogram"; text: string };

const PINNED_RAW = /^https:\/\/raw\.githubusercontent\.com\/[^/]+\/[^/]+\/[0-9a-f]{40}\//;

export function monogram(name: string): string {
  const words = name.split(/[^A-Za-z0-9]+/).filter(Boolean);
  return words.slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "?";
}

export function firmwareMark(name: string, logo: FirmwareLogo | null | undefined): FirmwareMark {
  if (logo?.kind === "emoji" && logo.emoji) return { type: "emoji", text: logo.emoji, label: name };
  const url = logo?.url ?? "";
  const ok = logo?.kind === "site" ? url.startsWith("https://") : PINNED_RAW.test(url);
  if (logo && ok) {
    return { type: "image", src: url, unoptimized: /\.svg(?:$|\?)/i.test(url), alt: `${name} logo` };
  }
  return { type: "monogram", text: monogram(name) };
}
