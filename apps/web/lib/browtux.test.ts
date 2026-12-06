import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  BROWTUX_MATCHER_PATTERN,
  createEspAtlasGuard,
  isExcludedStaticPath,
  resolveMode,
  resolveTimeoutMs,
  resolveTrustedClientIp,
  sanitizeCorrelationId,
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
