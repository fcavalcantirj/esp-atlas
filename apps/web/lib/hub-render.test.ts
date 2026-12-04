import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { prerenderedRequestTimeRoutes, REQUEST_TIME_ROUTES } from "../scripts/check-prerender.mjs";

// The typed indexes and /brands render at request time (2026-11-28): prerendered at build they were the empty,
// noindexed page, served to the first visitor after every deploy. Request time must not mean `no-store`: the
// catalog fetch keeps its Data Cache entry, so no route here may force dynamic rendering or opt out of caching.
const source = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const HUBS = ["app/boards/page.tsx", "app/modules/page.tsx", "app/socs/page.tsx", "app/brands/page.tsx"];
const CACHE_OPT_OUTS = /export const (revalidate|dynamic|fetchCache)\b|no-store|force-dynamic|noStore/;

function bodyOf(src: string, signature: string): string {
  const start = src.indexOf(signature);
  assert.notEqual(start, -1, `missing ${signature}`);
  const next = src.indexOf("\nexport ", start + signature.length);
  return src.slice(start, next === -1 ? undefined : next);
}

for (const path of HUBS) {
  test(`${path} decides robots at request time, never from a build-time render`, () => {
    const src = source(path);
    assert.match(src, /import \{ connection \} from "next\/server";/);
    assert.match(bodyOf(src, "export async function generateMetadata()"), /^\s*await connection\(\);/m);
    assert.doesNotMatch(src, CACHE_OPT_OUTS);
  });
}

test("the typed index list itself renders at request time", () => {
  const src = source("components/PartTypeIndex.tsx");
  assert.match(bodyOf(src, "export default async function PartTypeIndex("), /^\s*await connection\(\);/m);
  assert.doesNotMatch(src, CACHE_OPT_OUTS);
});

test("the /brands list itself renders at request time", () => {
  assert.match(bodyOf(source("app/brands/page.tsx"), "export default async function BrandsPage()"), /^\s*await connection\(\);/m);
});

test("the build check names exactly the request-time routes", () => {
  assert.deepEqual(REQUEST_TIME_ROUTES, ["/boards", "/modules", "/socs", "/brands", "/", "/wizard", "/debug"]);
});

test("the build check flags a prerendered request-time route and passes a clean manifest", () => {
  const routes = { "/how-we-work": {}, "/modules": {}, "/brands": {}, "/": {}, "/parts/esp32-s3": {} };
  assert.deepEqual(prerenderedRequestTimeRoutes({ routes }), ["/modules", "/brands", "/"]);
  assert.deepEqual(prerenderedRequestTimeRoutes({ routes: { "/how-we-work": {}, "/submit": {}, "/parts/esp32-s3": {} } }), []);
});

test("the build check refuses a manifest it cannot read instead of passing it", () => {
  for (const manifest of [null, {}, { routes: null }, "routes"]) {
    assert.throws(() => prerenderedRequestTimeRoutes(manifest));
  }
});

test("vercel-build runs the check after next build", () => {
  const { scripts } = JSON.parse(source("package.json")) as { scripts: Record<string, string> };
  assert.match(scripts["vercel-build"], /&& next build && node scripts\/check-prerender\.mjs$/);
});

// /, /wizard and /debug (2026-11-28): their build-time page was served to EVERY visitor until `revalidate` expired
// (measured on a fresh deployment: 5 minutes of an empty home and wizard; /debug's period was an hour). They render
// at request time like the indexes, and Vercel's CDN (only) caches each render per deployment, so they stay as
// fast as the old ISR HIT (~180 ms measured) without ever showing the empty build page.
const CDN_CACHED = { "/": ["app/page.tsx", "export default async function Home()"],
  "/wizard": ["app/wizard/page.tsx", "export default async function WizardPage()"],
  "/debug": ["app/debug/page.tsx", "export default async function DebugPage()"] } as const;

for (const [route, [path, signature]] of Object.entries(CDN_CACHED)) {
  test(`${route} renders at request time, never the empty build page`, () => {
    const src = source(path);
    assert.match(src, /import \{ connection \} from "next\/server";/);
    assert.match(bodyOf(src, signature), /^\s*await connection\(\);/m);
    assert.doesNotMatch(src, CACHE_OPT_OUTS);
  });
}

test("Vercel's CDN, and only it, caches the request-time home, wizard and debug pages", () => {
  const config = source("next.config.ts");
  for (const route of Object.keys(CDN_CACHED)) assert.ok(config.includes(`"${route}"`), route);
  assert.match(config, /key: "Vercel-CDN-Cache-Control", value: "max-age=300, stale-while-revalidate=86400"/);
  assert.doesNotMatch(config, /key: "(Cache-Control|CDN-Cache-Control)"/);
});
