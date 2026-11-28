// Run after `next build` (package.json `vercel-build`): fail the build when a route that must render at request
// time was prerendered anyway. `next build` reads no catalog (lib/api-server isBuildPhase), so a prerendered
// catalog index is the empty, noindexed page, and Vercel served it to the first visitor after every deploy
// (2026-11-28). A failed build keeps the previous deployment live, so this check fails closed.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

/** Catalog routes that must never come out of the build as static HTML. */
export const REQUEST_TIME_ROUTES = ["/boards", "/modules", "/socs", "/brands", "/", "/wizard", "/debug"];

/** The request-time routes a parsed `.next/prerender-manifest.json` lists as prerendered. */
export function prerenderedRequestTimeRoutes(manifest, routes = REQUEST_TIME_ROUTES) {
  const prerendered = manifest && typeof manifest === "object" ? manifest.routes : undefined;
  if (!prerendered || typeof prerendered !== "object") throw new Error("prerender-manifest.json has no `routes` map");
  return routes.filter((route) => Object.hasOwn(prerendered, route));
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const path = process.argv[2] ?? ".next/prerender-manifest.json";
  const bad = prerenderedRequestTimeRoutes(JSON.parse(readFileSync(path, "utf8")));
  if (bad.length > 0) {
    console.error(`check-prerender: prerendered at build, must render at request time: ${bad.join(", ")}`);
    process.exit(1);
  }
  console.log(`check-prerender: none of ${REQUEST_TIME_ROUTES.join(", ")} was prerendered`);
}
