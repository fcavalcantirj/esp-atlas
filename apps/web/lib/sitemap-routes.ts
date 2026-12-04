import type { MetadataRoute } from "next";
import { type DataLastmod, lastModifiedEntry, latestDate } from "./sitemap-lastmod.ts";

// The sitemap's always-present static content pages -- unlike app/sitemap.ts's
// catalog-driven entries (parts, firmware, brands, the typed indexes), these
// never depend on what the API returns, so the list is kept here, pure, and
// unit-tested directly instead of only through a full sitemap() run.
export function staticContentRoutes(siteUrl: string): MetadataRoute.Sitemap {
  return [
    { url: `${siteUrl}/`, changeFrequency: "daily", priority: 1 },
    { url: `${siteUrl}/wizard`, changeFrequency: "weekly", priority: 0.8 },
    { url: `${siteUrl}/how-we-work`, changeFrequency: "monthly", priority: 0.5 },
    { url: `${siteUrl}/submit`, changeFrequency: "monthly", priority: 0.5 },
  ];
}

/** The catalog-driven entries: one per part, one per brand hub, one per firmware. `lastModified` comes only from
 * `lastmod` (git committer dates written at build by scripts/data-lastmod.mjs): a part or firmware page carries
 * its own date, a brand hub the latest of its parts' dates, and anything without a date carries none. */
export function catalogRoutes(
  siteUrl: string,
  parts: ReadonlyArray<{ id: string; type: string; vendor_or_brand: string }>,
  firmware: ReadonlyArray<{ id: string }>,
  lastmod: DataLastmod | null,
): { partRoutes: MetadataRoute.Sitemap; brandRoutes: MetadataRoute.Sitemap; firmwareRoutes: MetadataRoute.Sitemap } {
  const partRoutes: MetadataRoute.Sitemap = parts.map((part) => ({
    url: `${siteUrl}/parts/${encodeURIComponent(part.id)}`,
    ...lastModifiedEntry(lastmod?.parts[part.id]),
    changeFrequency: "weekly",
    priority: part.type === "board" ? 0.8 : 0.7,
  }));

  // One hub per vendor/brand slug found in the records.
  const brands = [...new Set(parts.map((part) => part.vendor_or_brand))];
  const brandRoutes: MetadataRoute.Sitemap = brands
    .sort((a, b) => a.localeCompare(b))
    .map((brand) => ({
      url: `${siteUrl}/brands/${encodeURIComponent(brand)}`,
      ...lastModifiedEntry(latestDate(parts.filter((part) => part.vendor_or_brand === brand).map((part) => lastmod?.parts[part.id]))),
      changeFrequency: "weekly",
      priority: 0.6,
    }));

  const firmwareRoutes: MetadataRoute.Sitemap = firmware.map((fw) => ({
    url: `${siteUrl}/firmware/${encodeURIComponent(fw.id)}`,
    ...lastModifiedEntry(lastmod?.firmware[fw.id]),
    changeFrequency: "weekly",
    priority: 0.6,
  }));

  return { partRoutes, brandRoutes, firmwareRoutes };
}
