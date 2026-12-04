import type { MetadataRoute } from "next";
import { fetchAllPartsResult, fetchFirmwareList } from "@/lib/api-server";
import { SITE_URL } from "@/lib/site";
import { catalogRoutes, staticContentRoutes } from "@/lib/sitemap-routes";
import { readDataLastmod } from "@/lib/sitemap-lastmod";
import { isFirmware, isPart, validateCatalogCollection } from "@/lib/atlas-load";

// Rendered on request (never at build time — the Python API is not running
// during `next build`); the /parts and /firmware fetches underneath are each
// cached for an hour.
export const dynamic = "force-dynamic";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const [partsResult, firmwareResult] = await Promise.all([fetchAllPartsResult(), fetchFirmwareList()]);
  if (partsResult.status !== "ok" || firmwareResult.status !== "ok") {
    throw new Error("Catalog API unavailable; refusing to publish an incomplete sitemap");
  }
  const partsCollection = validateCatalogCollection(partsResult.data, "/parts", isPart);
  const firmwareCollection = validateCatalogCollection(firmwareResult.data, "/firmware", isFirmware);
  if (partsCollection.status !== "ok" || firmwareCollection.status !== "ok") {
    throw new Error(`Catalog API returned an incomplete sitemap collection: ${
      [partsCollection, firmwareCollection].filter((result) => result.status === "error")
        .map((result) => result.message).join(" ")}`);
  }
  const parts = partsCollection.records;
  const firmware = firmwareCollection.records;
  if (parts.length === 0 || firmware.length === 0) {
    throw new Error("Catalog API returned an empty collection; refusing to publish an incomplete sitemap");
  }

  const { partRoutes, brandRoutes, firmwareRoutes } = catalogRoutes(SITE_URL, parts, firmware, readDataLastmod());

  // /compare is noindex (a client-rendered tool), so it is no longer listed here.
  const staticRoutes: MetadataRoute.Sitemap = [
    ...staticContentRoutes(SITE_URL),
    ...(brandRoutes.length ? [{ url: `${SITE_URL}/brands`, changeFrequency: "weekly" as const, priority: 0.6 }] : []),
    // The typed indexes behind every part page's middle breadcrumb.
    ...(["/boards", "/modules", "/socs"] as const)
      .filter((path) => parts.some((p) => p.type === path.slice(1, -1)))
      .map((path) => ({ url: `${SITE_URL}${path}`, changeFrequency: "weekly" as const, priority: 0.6 })),
    ...(firmwareRoutes.length ? [{ url: `${SITE_URL}/firmware`, changeFrequency: "weekly" as const, priority: 0.6 }] : []),
  ];

  return [...staticRoutes, ...brandRoutes, ...firmwareRoutes, ...partRoutes];
}
