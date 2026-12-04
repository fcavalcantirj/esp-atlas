// The production promotion gate's probe (.github/workflows/deploy-check.yml).
//
// Why (2026-12-04, 19:17Z-19:52Z): a build whose every /api route answered 500 went live, because Vercel promoted it
// the moment it was built. With Vercel's Deployment Checks (https://vercel.com/docs/deployment-checks) a production
// deployment waits for this check; it passes only when each API path below answers 200 on the NEW deployment's own
// URL within TRIES attempts, DELAY_MS apart. A redirect is a failure and is never followed (the protection wall answers
// 302 when the bypass secret is wrong), and a request that hangs past TIMEOUT_MS is a failed attempt.
//
// Usage: VERCEL_AUTOMATION_BYPASS_SECRET=... node scripts/probe-deployment.mjs <deployment url>
//        exit 0 = every path 200; exit 1 = not promotable; one line per path either way.
import { pathToFileURL } from "node:url";

export const PATHS = ["/api/health", "/api/status", "/api/parts?limit=1"];
export const TRIES = 3;
export const DELAY_MS = 10_000;
export const TIMEOUT_MS = 30_000; // a cold start builds the catalog index at import (apps/web/api/index.py)

export function baseUrl(url) {
  const raw = String(url ?? "").trim();
  if (!raw) throw new Error("probe-deployment: no deployment url");
  const withScheme = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`;
  return withScheme.replace(/\/+$/, "");
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function attempt(url, secret, timeoutMs) {
  try {
    const res = await fetch(url, {
      redirect: "manual",
      headers: secret ? { "x-vercel-protection-bypass": secret } : {},
      signal: AbortSignal.timeout(timeoutMs),
    });
    await res.arrayBuffer().catch(() => undefined);
    return res.status;
  } catch {
    return 0;
  }
}

export async function probe({ base, secret, paths = PATHS, tries = TRIES, delayMs = DELAY_MS, timeoutMs = TIMEOUT_MS }) {
  const root = baseUrl(base);
  const results = [];
  for (const path of paths) {
    let status = 0;
    let attempts = 0;
    while (attempts < tries) {
      attempts += 1;
      status = await attempt(`${root}${path}`, secret, timeoutMs);
      if (status === 200) break;
      if (attempts < tries) await sleep(delayMs);
    }
    results.push({ path, status, attempts });
  }
  return { ok: results.every((r) => r.status === 200), results };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const target = process.argv[2];
  const { ok, results } = await probe({ base: target, secret: process.env.VERCEL_AUTOMATION_BYPASS_SECRET ?? "" });
  for (const r of results) console.log(`probe-deployment: ${r.path} -> ${r.status || "no answer"} after ${r.attempts} attempt(s)`);
  console.log(ok ? `probe-deployment: PROMOTABLE ${baseUrl(target)}` : `probe-deployment: NOT PROMOTABLE ${baseUrl(target)}`);
  process.exit(ok ? 0 : 1);
}
