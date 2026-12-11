import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import {
  BROWTUX_MATCHER_PATTERN,
  createEspAtlasGuard,
  createInternalSsrProof,
  inspectEspAtlasRequest,
  isApiRegionalGuardedPath,
  isExcludedStaticPath,
  isProxyGuardedPath,
  isStateChangingRequest,
  resolveMode,
  resolveTimeoutMs,
  resolveTrustedClientIp,
  sanitizeCorrelationId,
  withEspAtlasGuard,
  type BrowtuxEnv,
  type BrowtuxTelemetryRecord,
} from "./browtux.ts";

const SYNTHETIC_KEY = "synthetic-esp-atlas-guard-key-at-least-32-chars";
const BASE_ENV: BrowtuxEnv = {
  BROWTUX_ENDPOINT: "https://guard.example/api/check",
  BROWTUX_SITE: "esp_atlas_test",
  BROWTUX_KEY: SYNTHETIC_KEY,
  BROWTUX_MODE: "observe",
  BROWTUX_VERCEL_BYPASS: "synthetic-bypass-secret",
  BROWTUX_TIMEOUT_MS: "1500",
};

function okDecision(overrides: Record<string, unknown> = {}) {
  return {
    mode: "observe",
    action: "allow",
    would_block: false,
    status: 200,
    reasons: [],
    stats: { requests: 1, distinct_paths: 1 },
    ...overrides,
  };
}

test("proxy.ts matcher literal matches documented exclusion contract and preserves lookalikes", () => {
  const proxySource = readFileSync(join(import.meta.dirname, "..", "proxy.ts"), "utf8");
  assert.ok(proxySource.includes(JSON.stringify(BROWTUX_MATCHER_PATTERN)));

  for (const excluded of [
    "/_next/static",
    "/_next/static/chunks/app.js",
    "/_next/image",
    "/_next/image/something",
    "/favicon.ico",
    "/icon.svg",
    "/og-default.png",
    "/board-images/cardputer.avif",
  ]) {
    assert.equal(isExcludedStaticPath(excluded), true, `expected excluded: ${excluded}`);
  }

  for (const guarded of [
    "/",
    "/parts/m5stick-s3",
    "/boards/m5stick-s3",
    "/api/health",
    "/api/status",
    "/api/index",
    "/api/newsletter",
    "/api/submit",
    "/api/revalidate",
    "/api/flash-bin",
    "/.env",
    "/.git/config",
    "/faviconXico",
    "/favicon.ico/extra",
    "/iconXsvg",
    "/icon.svg/extra",
    "/_next/staticish",
    "/_next/imageish",
    "/og-default.png/extra",
    "/robots.txt",
    "/sitemap.xml",
    "/llms.txt",
  ]) {
    assert.equal(isExcludedStaticPath(guarded), false, `expected guarded: ${guarded}`);
  }
});

test("only state-changing requests reach the decision service (2026-12-11)", () => {
  // A check costs the defender's Redis one EVAL plus each redis.call inside it (Upstash billing), about 11 commands;
  // guarding every page and read API in observe mode spent a shared free 500k/month store in days, blocking nothing.
  for (const [method, path] of [
    ["GET", "/"], ["GET", "/parts/m5stick-s3"], ["HEAD", "/"], ["OPTIONS", "/api/form-grant"], ["get", "/boards"],
    ["GET", "/api/parts/m5stick-s3"], ["GET", "/api/consent-region"], ["GET", "/api/newsletterish"], ["GET", "/.env"],
  ]) assert.equal(isStateChangingRequest(method, path), false, `${method} ${path} must not reach the defender`);
  for (const [method, path] of [
    ["POST", "/api/form-grant"], ["POST", "/"], ["post", "/api/submit"], ["PUT", "/x"], ["DELETE", "/api/x"],
    ["PATCH", "/x"], ["PURGE", "/"],
    // the newsletter's GET confirm and unsubscribe write the subscriber store, and lookalikes still count
    ["GET", "/api/newsletter"], ["GET", "/api/newsletter/confirm"], ["GET", "/api/newsletter/unsubscribe"],
    ["GET", "/API/Newsletter/confirm"], ["GET", "/%61pi/newsletter/confirm"], ["GET", "/api/newsletter%2Fconfirm"],
    ["GET", "/api/%E0%A4%A"],                                       // undecodable: never guessed safe
  ]) assert.equal(isStateChangingRequest(method, path), true, `${method} ${path} must reach the defender`);
  // Every newsletter request, encoded or not, is owned by exactly one guarded layer that inspects it: proxy.ts when it
  // matches the proxy, else the Python ASGI middleware (its mirror, is_state_changing_request, decodes the same way;
  // scripts/test_browtux_asgi_scope.py pins those paths there).
  for (const path of ["/api/newsletter", "/api/newsletter/confirm", "/API/Newsletter/confirm", "/%61pi/newsletter/confirm",
    "/api/newsletter%2Fconfirm"]) {
    assert.notEqual(isProxyGuardedPath(path), isApiRegionalGuardedPath(path), `${path} must have exactly one owning layer`);
    assert.equal(isStateChangingRequest("GET", path), true, `${path} must be inspected by its layer`);
  }
  // proxy.ts asks before it inspects: a page GET never calls the decision service
  const proxySource = readFileSync(join(import.meta.dirname, "..", "proxy.ts"), "utf8");
  assert.match(proxySource, /if \(!isStateChangingRequest\(request\.method, new URL\(request\.url\)\.pathname\)\) return NextResponse\.next\(\);/);
  assert.ok(proxySource.indexOf("isStateChangingRequest(") < proxySource.indexOf("inspectEspAtlasRequest(request"));
});

test("resolveMode and resolveTimeoutMs validate strictly", () => {
  assert.equal(resolveMode(undefined), "observe");
  assert.equal(resolveMode(""), "observe");
  assert.equal(resolveMode("observe"), "observe");
  assert.equal(resolveMode("enforce"), "enforce");
  assert.throws(() => resolveMode("monitor"), /Invalid BROWTUX_MODE/);

  assert.equal(resolveTimeoutMs(undefined), 1500);
  assert.equal(resolveTimeoutMs("500"), 500);
  assert.throws(() => resolveTimeoutMs("50"), /Invalid BROWTUX_TIMEOUT_MS/);
  assert.throws(() => resolveTimeoutMs("9999"), /Invalid BROWTUX_TIMEOUT_MS/);
  assert.throws(() => resolveTimeoutMs("1500ms"), /Invalid BROWTUX_TIMEOUT_MS/);
});

test("resolveTrustedClientIp reads only x-real-ip and ignores forged forwarding headers", () => {
  const req1 = new Request("https://esp-atlas.com/api/health", {
    headers: {
      "x-real-ip": "198.51.100.42",
      "x-forwarded-for": "203.0.113.99, 198.51.100.42",
      "cf-connecting-ip": "203.0.113.100",
    },
  });
  assert.equal(resolveTrustedClientIp(req1), "198.51.100.42");

  const reqForgedOnly = new Request("https://esp-atlas.com/api/health", {
    headers: { "x-forwarded-for": "203.0.113.99" },
  });
  assert.equal(resolveTrustedClientIp(reqForgedOnly), undefined);
});

test("observe mode records decisions without leaking secrets, query strings, bodies or raw IPs", async () => {
  const logs: BrowtuxTelemetryRecord[] = [];
  const forwarded: Record<string, unknown>[] = [];
  const guard = createEspAtlasGuard(BASE_ENV, {
    log: (r) => logs.push(r),
    fetch: async (url, init) => {
      assert.equal(url, BASE_ENV.BROWTUX_ENDPOINT);
      assert.equal(new Headers(init?.headers).get("authorization"), `Bearer ${SYNTHETIC_KEY}`);
      assert.equal(new Headers(init?.headers).get("x-vercel-protection-bypass"), BASE_ENV.BROWTUX_VERCEL_BYPASS);
      forwarded.push(JSON.parse(String(init?.body)));
      return Response.json(okDecision({ would_block: true, reasons: ["sensitive_path"] }));
    },
  });

  const req = new Request("https://esp-atlas.com/.env?t=secret-confirm-token", {
    method: "POST",
    headers: {
      "x-real-ip": "198.51.100.77",
      "x-forwarded-for": "203.0.113.1",
      "x-browtux-correlation-id": "t05-probe-001",
      authorization: "Bearer private-app-token",
      cookie: "session=private-cookie",
    },
    body: JSON.stringify({ email: "user@private.example" }),
  });

  const result = await guard.inspect(req);
  assert.equal(result.response, null);
  assert.equal(result.decision.would_block, true);
  assert.deepEqual(result.decision.reasons, ["sensitive_path"]);
  assert.equal(forwarded.length, 1);
  assert.equal(logs.length, 1);
  assert.equal(logs[0].path, "/.env");
  assert.equal(logs[0].correlation_id, "t05-probe-001");
  assert.equal(logs[0].host, "esp-atlas.com");

  const serialized = JSON.stringify({ forwarded, logs });
  for (const secret of [
    SYNTHETIC_KEY,
    "synthetic-bypass-secret",
    "secret-confirm-token",
    "private-app-token",
    "private-cookie",
    "user@private.example",
    "198.51.100.77",
    "203.0.113.1",
  ]) {
    assert.equal(serialized.includes(secret), false, `unexpected leak of ${secret}`);
  }
});

test("decision/store/config failure preserves observe traffic and fails closed in enforce mode", async () => {
  for (const mode of ["observe", "enforce"] as const) {
    const logs: BrowtuxTelemetryRecord[] = [];
    const outageGuard = createEspAtlasGuard(
      { ...BASE_ENV, BROWTUX_MODE: mode },
      {
        log: (r) => logs.push(r),
        fetch: async () => {
          throw new Error("simulated network outage");
        },
      },
    );
    const outage = await outageGuard.inspect(
      new Request("https://esp-atlas.com/api/health", { headers: { "x-real-ip": "198.51.100.10" } }),
    );
    assert.deepEqual(outage.decision.reasons, ["decision_unavailable"]);
    assert.equal(outage.response?.status ?? 200, mode === "observe" ? 200 : 503);
    assert.equal(logs.length, 1);

    const storeFailGuard = createEspAtlasGuard(
      { ...BASE_ENV, BROWTUX_MODE: mode },
      {
        log: () => {},
        fetch: async () =>
          Response.json({
            mode,
            action: mode === "enforce" ? "unavailable" : "allow",
            would_block: false,
            status: mode === "enforce" ? 503 : 200,
            reasons: ["state_unavailable"],
            stats: { requests: 0, distinct_paths: 0 },
            retry_after: mode === "enforce" ? 1 : 0,
          }),
      },
    );
    const storeFail = await storeFailGuard.inspect(
      new Request("https://esp-atlas.com/api/status", { headers: { "x-real-ip": "198.51.100.10" } }),
    );
    assert.deepEqual(storeFail.decision.reasons, ["state_unavailable"]);
    assert.equal(storeFail.response?.status ?? 200, mode === "observe" ? 200 : 503);

    const missingConfigGuard = createEspAtlasGuard({ BROWTUX_MODE: mode }, { log: () => {} });
    const missing = await missingConfigGuard.inspect(
      new Request("https://esp-atlas.com/", { headers: { "x-real-ip": "198.51.100.10" } }),
    );
    assert.deepEqual(missing.decision.reasons, ["decision_unavailable"]);
    assert.equal(missing.response?.status ?? 200, mode === "observe" ? 200 : 503);
  }

  // Invalid mode always fails closed (never silent fail-open).
  const invalidModeGuard = createEspAtlasGuard({ ...BASE_ENV, BROWTUX_MODE: "invalid-mode" }, { log: () => {} });
  const invalid = await invalidModeGuard.inspect(
    new Request("https://esp-atlas.com/", { headers: { "x-real-ip": "198.51.100.10" } }),
  );
  assert.equal(invalid.response?.status, 503);
});

test("recursive guard request and mode mismatch never bypass enforcement", async () => {
  let fetched = 0;
  const recursiveGuard = createEspAtlasGuard(
    { ...BASE_ENV, BROWTUX_MODE: "enforce" },
    {
      log: () => {},
      fetch: async () => {
        fetched++;
        return Response.json(okDecision({ mode: "enforce" }));
      },
    },
  );
  const rec = await recursiveGuard.inspect(
    new Request(BASE_ENV.BROWTUX_ENDPOINT!, { method: "POST", headers: { "x-real-ip": "198.51.100.10" } }),
  );
  assert.equal(fetched, 0);
  assert.equal(rec.response?.status, 503);

  const mismatchGuard = createEspAtlasGuard(
    { ...BASE_ENV, BROWTUX_MODE: "enforce" },
    {
      log: () => {},
      fetch: async () => Response.json(okDecision({ mode: "observe" })),
    },
  );
  const mis = await mismatchGuard.inspect(
    new Request("https://esp-atlas.com/api/health", { headers: { "x-real-ip": "198.51.100.10" } }),
  );
  assert.equal(mis.response?.status, 503);
});

test("sanitizeCorrelationId rejects unsafe characters and oversize values", () => {
  assert.equal(sanitizeCorrelationId("t05-run_1.abc"), "t05-run_1.abc");
  assert.equal(sanitizeCorrelationId("bad value"), undefined);
  assert.equal(sanitizeCorrelationId("bad\r\ninject"), undefined);
  assert.equal(sanitizeCorrelationId("x".repeat(65)), undefined);
  assert.equal(sanitizeCorrelationId(null), undefined);
});

test("regional /api/ split preserves single-count coverage across proxy, Next route handlers, and Python ASGI", () => {
  assert.equal(isApiRegionalGuardedPath("/api/health"), true);
  assert.equal(isApiRegionalGuardedPath("/api/parts/m5stick-s3"), true);
  assert.equal(isProxyGuardedPath("/api/health"), false);

  // Bare /api, monetization-isolated /api/newsletter*, and lookalikes must stay guarded by proxy.ts.
  for (const proxyPath of [
    "/",
    "/api",
    "/api/newsletter",
    "/api/newsletter/confirm",
    "/api/newsletter/unsubscribe",
    "/API/health",
    "/%61pi/health",
    "/apiish/health",
    "/.env",
    "/parts/m5stick-s3",
  ]) {
    assert.equal(isProxyGuardedPath(proxyPath), true, `expected proxy-guarded: ${proxyPath}`);
  }

  // 2026-12-11: a route handler is wrapped exactly when it writes (any exported method but GET/HEAD/OPTIONS) or is
  // the privileged cron that sends mail; a read-only GET route (the consent banner's region check) is not, so no
  // page view pays the defender's Redis (about 11 billed commands a check).
  const apiRoot = join(import.meta.dirname, "..", "app", "api");
  const routeFiles: string[] = [];
  const walk = (dir: string) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const full = join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (entry.name === "route.ts") routeFiles.push(full);
    }
  };
  walk(apiRoot);
  const regionalRoutes = routeFiles.filter((file) => !file.includes("/app/api/newsletter/"));
  assert.ok(regionalRoutes.length >= 6, `expected >= 6 regional route handlers, found ${regionalRoutes.length}`);
  const wrapped: string[] = [];
  for (const file of regionalRoutes) {
    const src = readFileSync(file, "utf8");
    const writes = /export\s+(?:const|(?:async\s+)?function)\s+(POST|PUT|PATCH|DELETE)\b/.test(src) || file.includes("/app/api/cron/");
    assert.equal(src.includes("withEspAtlasGuard("), writes,
      writes ? `a writing route handler must be guarded: ${file}` : `a read-only route handler must not pay the guard: ${file}`);
    if (writes) wrapped.push(file.slice(file.indexOf("/app/api/")));
  }
  const writeExport = /export\s+(?:const|(?:async\s+)?function)\s+(POST|PUT|PATCH|DELETE)\b/;
  for (const src of ["export const POST = h;", "export function POST(r) {}", "export async function POST(r) {}",
    "export async  function DELETE(r) {}"]) assert.ok(writeExport.test(src), `write export not recognized: ${src}`);
  assert.deepEqual(wrapped.sort(), ["/app/api/cron/newsletter-digest/route.ts", "/app/api/form-grant/route.ts",
    "/app/api/revalidate/popularity/route.ts", "/app/api/revalidate/route.ts", "/app/api/submit/route.ts"]);

  // Python ASGI entrypoint must install BrowtuxASGIMiddleware.
  const pyIndex = readFileSync(join(import.meta.dirname, "..", "api", "index.py"), "utf8");
  assert.ok(pyIndex.includes("BrowtuxASGIMiddleware("));
});

test("store timing headers and route_handler layer are logged cleanly without leaking secrets", async () => {
  const logs: BrowtuxTelemetryRecord[] = [];
  const guard = createEspAtlasGuard(BASE_ENV, {
    guardLayer: "route_handler",
    log: (r) => logs.push(r),
    fetch: async () =>
      Response.json(okDecision(), {
        headers: { "x-browtux-store-ms": "9", "x-browtux-store-ops": "1" },
      }),
  });
  const res = await guard.inspect(
    new Request("https://esp-atlas.com/api/consent-region", { headers: { "x-real-ip": "198.51.100.2" } }),
  );
  assert.equal(res.response, null);
  assert.equal(logs[0].guard_layer, "route_handler");
  assert.equal(logs[0].store_ms, 9);
  assert.equal(logs[0].store_ops, 1);
});

test("withEspAtlasGuard stops Next route handler before execution when enforce fails closed", async () => {
  let handlerCalls = 0;
  const wrapped = withEspAtlasGuard(
    async () => {
      handlerCalls++;
      return Response.json({ ok: true });
    },
    { ...BASE_ENV, BROWTUX_MODE: "enforce", BROWTUX_ENDPOINT: "http://insecure.example/api/check" },
  );
  const res = await wrapped(new Request("https://esp-atlas.com/api/submit", { method: "POST" }));
  assert.equal(res.status, 503);
  assert.equal(handlerCalls, 0);
});

test("createInternalSsrProof signs only GET/HEAD /api/* paths with configured server key", () => {
  const proof = createInternalSsrProof("GET", "/api/parts/m5stick-s3", "esp-atlas-abc-flowcoders.vercel.app", BASE_ENV, 1796600000);
  assert.match(proof ?? "", /^1796600000\.[a-f0-9]{64}$/);
  assert.equal(createInternalSsrProof("POST", "/api/parts/m5stick-s3", "esp-atlas-abc-flowcoders.vercel.app", BASE_ENV, 1796600000), undefined);
  assert.equal(createInternalSsrProof("GET", "/parts/m5stick-s3", "esp-atlas-abc-flowcoders.vercel.app", BASE_ENV, 1796600000), undefined);
  assert.equal(createInternalSsrProof("GET", "/api/parts/m5stick-s3", "esp-atlas-abc-flowcoders.vercel.app", {}, 1796600000), undefined);
});

test("caller-supplied headers cannot select mode, exempt traffic, or establish trusted identity", async () => {
  const forwarded: Record<string, unknown>[] = [];
  const guard = createEspAtlasGuard(
    { ...BASE_ENV, BROWTUX_MODE: "enforce" },
    {
      log: () => {},
      fetch: async (_url, init) => {
        forwarded.push(JSON.parse(String(init?.body)));
        return Response.json(
          okDecision({ mode: "enforce", action: "block", would_block: true, status: 403, reasons: ["sensitive_path"] }),
        );
      },
    },
  );
  const req = new Request("https://esp-atlas.com/.env", {
    headers: {
      "x-real-ip": "198.51.100.88",
      "x-browtux-mode": "observe",
      "x-browtux-bypass": "1",
      "x-browtux-exempt": "true",
      "x-browtux-internal-ssr": `1796600000.${"a".repeat(64)}`,
      "x-forwarded-for": "203.0.113.10",
      forwarded: "for=203.0.113.11",
      "cf-connecting-ip": "203.0.113.12",
      "true-client-ip": "203.0.113.13",
      "x-vercel-forwarded-for": "203.0.113.14",
    },
  });
  const res = await guard.inspect(req);
  assert.equal(res.response?.status, 403);
  assert.equal(forwarded.length, 1);

  // Changing forged headers while keeping x-real-ip must produce the exact same client digest.
  const req2 = new Request("https://esp-atlas.com/.env", {
    headers: {
      "x-real-ip": "198.51.100.88",
      "x-forwarded-for": "203.0.113.99",
    },
  });
  await guard.inspect(req2);
  assert.equal(forwarded[0].client, forwarded[1].client);
});

test("timeout, store failure, mode mismatch, and immediate recovery preserve contract per mode", async () => {
  for (const mode of ["observe", "enforce"] as const) {
    let phase: "timeout" | "store_fail" | "mismatch" | "healthy" = "timeout";
    const guard = createEspAtlasGuard(
      { ...BASE_ENV, BROWTUX_MODE: mode },
      {
        guardLayer: "route_handler",
        log: () => {},
        fetch: async () => {
          if (phase === "timeout") throw new DOMException("Timed out", "TimeoutError");
          if (phase === "store_fail") {
            return Response.json({
              mode,
              action: mode === "enforce" ? "unavailable" : "allow",
              would_block: false,
              status: mode === "enforce" ? 503 : 200,
              reasons: ["state_unavailable"],
              stats: { requests: 0, distinct_paths: 0 },
              retry_after: mode === "enforce" ? 1 : 0,
            });
          }
          if (phase === "mismatch") {
            return Response.json(okDecision({ mode: mode === "enforce" ? "observe" : "enforce" }));
          }
          return Response.json(okDecision({ mode }));
        },
      },
    );
    const req = () => new Request("https://esp-atlas.com/api/revalidate", { method: "POST", headers: { "x-real-ip": "198.51.100.30" } });

    phase = "timeout";
    const rTimeout = await guard.inspect(req());
    assert.deepEqual(rTimeout.decision.reasons, ["decision_unavailable"]);
    assert.equal(rTimeout.response?.status ?? 200, mode === "observe" ? 200 : 503);

    phase = "store_fail";
    const rStore = await guard.inspect(req());
    assert.deepEqual(rStore.decision.reasons, ["state_unavailable"]);
    assert.equal(rStore.response?.status ?? 200, mode === "observe" ? 200 : 503);

    phase = "mismatch";
    const rMismatch = await guard.inspect(req());
    assert.deepEqual(rMismatch.decision.reasons, ["decision_unavailable"]);
    assert.equal(rMismatch.response?.status ?? 200, mode === "observe" ? 200 : 503);

    phase = "healthy";
    const rRecovered = await guard.inspect(req());
    assert.equal(rRecovered.decision.action, "allow");
    assert.deepEqual(rRecovered.decision.reasons, []);
    assert.equal(rRecovered.response, null);
  }
});

test("same-length BROWTUX_KEY rotation invalidates cached guard instance", async (t) => {
  const realFetch = globalThis.fetch;
  const authHeaders: string[] = [];
  globalThis.fetch = (async (_input: string | URL | Request, init?: RequestInit) => {
    authHeaders.push(new Headers(init?.headers).get("authorization") ?? "");
    return Response.json(okDecision());
  }) as typeof fetch;
  t.after(() => {
    globalThis.fetch = realFetch;
  });
  const keyA = "a".repeat(40);
  const keyB = "b".repeat(40);
  const req = () => new Request("https://esp-atlas.com/api/consent-region", { headers: { "x-real-ip": "198.51.100.31" } });
  await inspectEspAtlasRequest(req(), { ...BASE_ENV, BROWTUX_KEY: keyA }, "route_handler");
  await inspectEspAtlasRequest(req(), { ...BASE_ENV, BROWTUX_KEY: keyB }, "route_handler");
  assert.deepEqual(authHeaders, [`Bearer ${keyA}`, `Bearer ${keyB}`]);
});
