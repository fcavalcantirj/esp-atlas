import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { NextConfig } from "next";
import { parseFunding } from "./lib/donate";

// Donation handles (SPEC-monetization.md §3): .github/FUNDING.yml is the single source; it is read here, at build,
// because a Vercel build cannot read GitHub Actions variables. No file, or a key that is not a plain handle: no link.
function fundingFile(): string | null {
  try {
    return readFileSync(join(process.cwd(), "..", "..", ".github", "FUNDING.yml"), "utf8");
  } catch {
    return null;
  }
}
const funding = parseFunding(fundingFile());

// Firmware logos (jr/firmware_logo.py): repository images pinned to a commit on raw.githubusercontent.com, and website
// images only from the hosts in schema/logo-hosts.json (a host joins by reviewed PR). Nothing else is optimized.
const logoHosts: string[] = JSON.parse(readFileSync(join(process.cwd(), "..", "..", "schema", "logo-hosts.json"), "utf8")).hosts;

const nextConfig: NextConfig = {
  agentRules: false,
  env: { NEXT_PUBLIC_FUNDING_GITHUB: funding.github ?? "", NEXT_PUBLIC_FUNDING_KOFI: funding.ko_fi ?? "" },
  // Inline the CSS into each HTML response instead of a render-blocking stylesheet request (2026-11-18).
  // Lighthouse mobile, real throttling, local production build, 3 interleaved runs: first paint / LCP
  // home 1620 -> 876 ms, /parts/esp32-c6 1639 -> 987 ms. Cost: ~30 KB more compressed HTML per full page
  // load and no separate CSS cache; visits average 1.6 pages and arrive mostly from search, so first view wins.
  experimental: { inlineCss: true },
  // The sitemap reads the git-dated <lastmod> file that scripts/data-lastmod.mjs writes during the build
  // (lib/sitemap-lastmod.ts); it is read with fs at request time, so it is traced into the function explicitly.
  // The home reads its card order (lib/home-order.ts) the same way: copied from docs/telemetry at build. So does the
  // weekly newsletter cron (lib/newsletter/digest.ts, SPEC-monetization.md §7) with the recipes' first-seen dates.
  outputFileTracingIncludes: {
    "/sitemap.xml": ["./lib/generated/data-lastmod.json"],
    "/": ["./lib/generated/home-order.json"],
    "/api/cron/newsletter-digest": ["./lib/generated/recipes-seen.json"],
  },
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "raw.githubusercontent.com", pathname: "/**" },
      ...logoHosts.map((hostname) => ({ protocol: "https" as const, hostname, pathname: "/**" })),
    ],
  },
  // /, /wizard and /debug render at request time (never the empty build page). Vercel's CDN, and only it, caches
  // each render per deployment for five minutes and serves it stale while it refreshes, so they stay as fast as
  // the old ISR page; browsers still get Next's private, no-cache header (2026-11-28 preview spike).
  async headers() {
    return ["/", "/wizard", "/debug"].map((source) => ({
      source,
      headers: [{ key: "Vercel-CDN-Cache-Control", value: "max-age=300, stale-while-revalidate=86400" }],
    }));
  },
  async redirects() {
    return [{ source: "/boards/:id", destination: "/parts/:id", permanent: true }];
  },
};

export default nextConfig;
