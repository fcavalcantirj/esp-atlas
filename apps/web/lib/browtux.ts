// Minimal browtux HTTP web-guard integration for esp-atlas ingress.
// Only pseudonymous metadata (site, method, pathname, HMAC client ID) is sent to the
// external Go decision service; bodies, query strings, cookies, and auth headers stay local.
//
// Routing placement (T13 latency fix):
// - Non-/api/* pages & probes are guarded by proxy.ts (global Routing Middleware).
// - Exact /api/* routes are guarded in-region (iad1, co-located with the defender and Redis)
//   by withEspAtlasGuard (Next.js Route Handlers) and api/index.py BrowtuxASGIMiddleware
//   (Python FastAPI rewrites), eliminating a cross-region double round-trip on every API call
//   while keeping every active ingress guarded once.
//
// Scope (2026-12-11): only state-changing requests reach the decision service (isStateChangingRequest): any
// method but GET/HEAD/OPTIONS, plus every /api/newsletter* request (its GET confirm and unsubscribe write the
// subscriber store). Route handlers are wrapped only when they write, or are the privileged cron that sends mail.
// Why: a check costs the decision service's Redis one EVAL plus every redis.call inside it (Upstash billing), about
// eleven commands. Guarding every page view and read API in observe mode spent a shared free 500k/month store in
// days, took the newsletter's subscriber store down with it, and blocked nothing. Page views stay behind Vercel's
// edge firewall; page observation comes back only on the decision service's own store at a few commands a check.
import { createHash, createHmac } from "node:crypto";
import { ipAddress } from "@vercel/functions";
import { createWebGuard, type Decision, type GuardTiming, type Mode } from "@browtux/web-guard";

// Exclude only exact reserved static assets plus exact lowercase /api/* routes that are
// guarded in-region in iad1 by Next.js Route Handlers and api/index.py ASGI middleware.
// Keep /api/newsletter* (isolated by SPEC-monetization.md §5) and lookalikes (/api, /API/*,
// /%61pi/*, /faviconXico, /_next/staticish) guarded by proxy.ts.
export const BROWTUX_MATCHER_PATTERN =
  "/((?!api/(?!newsletter(?:/|$))|_next/static(?:/|$)|_next/image(?:/|$)|favicon\\.ico$|icon\\.svg$|og-default\\.png$|board-images/cardputer\\.avif$).*)";

export const BROWTUX_EXCLUDED_STATIC_ASSETS = [
  "/_next/static/*",
  "/_next/image*",
  "/favicon.ico",
  "/icon.svg",
  "/og-default.png",
  "/board-images/cardputer.avif",
] as const;

const EXCLUDED_PATH_RE =
  /^\/(?:_next\/static(?:\/|$)|_next\/image(?:\/|$)|favicon\.ico$|icon\.svg$|og-default\.png$|board-images\/cardputer\.avif$)/;

const CORRELATION_ID_RE = /^[a-zA-Z0-9._-]{1,64}$/;
const SITE_RE = /^[a-zA-Z0-9_-]{1,64}$/;
const DEFAULT_TIMEOUT_MS = 1500;
const MAX_LOG_PATH_LEN = 128;

export type GuardLayer = "proxy" | "route_handler";

export interface BrowtuxEnv {
  [key: string]: string | undefined;
  BROWTUX_ENDPOINT?: string;
  BROWTUX_SITE?: string;
  BROWTUX_KEY?: string;
  BROWTUX_MODE?: string;
  BROWTUX_VERCEL_BYPASS?: string;
  BROWTUX_TIMEOUT_MS?: string;
  BROWTUX_ALLOW_LOOPBACK_HTTP?: string;
  VERCEL_URL?: string;
}

export interface BrowtuxTelemetryRecord {
  event: "browtux_decision";
  ts: string;
  site: string;
  mode: Mode | "invalid";
  action: Decision["action"];
  would_block: boolean;
  status: number;
  reasons: string[];
  requests: number;
  distinct_paths: number;
  method: string;
  path: string;
  host: string;
  guard_ms: number;
  guard_layer: GuardLayer;
  store_ms?: number;
  store_ops?: number;
  config_error?: boolean;
  correlation_id?: string;
}

export interface EspAtlasGuardOptions {
  fetch?: typeof fetch;
  identify?: (request: Request) => string | undefined | Promise<string | undefined>;
  log?: (record: BrowtuxTelemetryRecord) => void;
  guardLayer?: GuardLayer;
}

export interface EspAtlasGuard {
  inspect(request: Request): Promise<{ decision: Decision; response: Response | null; timing?: GuardTiming }>;
}

export function isExcludedStaticPath(pathname: string): boolean {
  return EXCLUDED_PATH_RE.test(pathname);
}

/** Exact lowercase /api/* routes (except monetization-isolated /api/newsletter*) are guarded in-region (iad1). */
export function isApiRegionalGuardedPath(pathname: string): boolean {
  return pathname.startsWith("/api/") && pathname !== "/api/newsletter" && !pathname.startsWith("/api/newsletter/");
}

const READ_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/** Whether this request may reach the decision service: any method but GET/HEAD/OPTIONS, and every
 *  /api/newsletter* request after percent-decoding and lowercasing (lookalikes count; an undecodable path is never
 *  guessed safe). Mirrors api/_browtux_guard.py is_state_changing_request. */
export function isStateChangingRequest(method: string, pathname: string): boolean {
  if (!READ_METHODS.has(method.trim().toUpperCase())) return true;
  let path: string;
  try {
    path = decodeURIComponent(pathname).toLowerCase();
  } catch {
    return true;
  }
  return path === "/api/newsletter" || path.startsWith("/api/newsletter/");
}

/** Whether proxy.ts Routing Middleware intercepts this path. */
export function isProxyGuardedPath(pathname: string): boolean {
  return !isExcludedStaticPath(pathname) && !isApiRegionalGuardedPath(pathname);
}

/** Cryptographic server-only proof for esp-atlas SSR self-fetches to its own VERCEL_URL /api/*. */
export function createInternalSsrProof(
  method: string,
  pathname: string,
  host: string,
  env: BrowtuxEnv = process.env,
  nowEpochSeconds = Math.floor(Date.now() / 1000),
): string | undefined {
  const key = env.BROWTUX_KEY ?? "";
  const site = (env.BROWTUX_SITE ?? "").trim();
  const normalizedHost = host.trim().toLowerCase();
  const normalizedMethod = method.trim().toUpperCase();
  if (
    key.length < 32 ||
    !SITE_RE.test(site) ||
    !normalizedHost ||
    (normalizedMethod !== "GET" && normalizedMethod !== "HEAD") ||
    !pathname.startsWith("/api/")
  ) {
    return undefined;
  }
  const ts = String(nowEpochSeconds);
  const sig = createHmac("sha256", key)
    .update(`browtux-internal-ssr-v1\n${site}\n${normalizedHost}\n${normalizedMethod}\n${pathname}\n${ts}`)
    .digest("hex");
  return `${ts}.${sig}`;
}

export function resolveMode(raw?: string): Mode {
  const value = (raw ?? "").trim();
  if (value === "" || value === "observe") return "observe";
  if (value === "enforce") return "enforce";
  throw new Error("Invalid BROWTUX_MODE");
}

export function resolveTimeoutMs(raw?: string): number {
  const value = (raw ?? "").trim();
  if (value === "") return DEFAULT_TIMEOUT_MS;
  if (!/^\d+$/.test(value)) throw new Error("Invalid BROWTUX_TIMEOUT_MS");
  const parsed = Number.parseInt(value, 10);
  if (!Number.isInteger(parsed) || parsed < 100 || parsed > 5000) {
    throw new Error("Invalid BROWTUX_TIMEOUT_MS");
  }
  return parsed;
}

export function sanitizeCorrelationId(raw: string | null | undefined): string | undefined {
  if (typeof raw !== "string") return undefined;
  const trimmed = raw.trim();
  return CORRELATION_ID_RE.test(trimmed) ? trimmed : undefined;
}

/** Reads Vercel's platform-set client IP header (x-real-ip via @vercel/functions).
 *  Caller-supplied X-Forwarded-For values are never trusted by this resolver. */
export function resolveTrustedClientIp(request: Request): string | undefined {
  const ip = ipAddress(request);
  if (typeof ip !== "string") return undefined;
  const trimmed = ip.trim();
  return trimmed.length > 0 && trimmed.length <= 512 ? trimmed : undefined;
}

function defaultLog(record: BrowtuxTelemetryRecord): void {
  console.info(JSON.stringify(record));
}

function safePathname(requestUrl: string): { pathname: string; host: string } {
  try {
    const parsed = new URL(requestUrl);
    const pathname = parsed.pathname.slice(0, MAX_LOG_PATH_LEN);
    return { pathname, host: parsed.hostname.toLowerCase() };
  } catch {
    return { pathname: "/invalid", host: "unknown" };
  }
}

function unavailableResult(mode: Mode | "invalid"): { decision: Decision; response: Response | null; timing: GuardTiming } {
  const failClosed = mode !== "observe";
  const decision: Decision = {
    mode: mode === "observe" ? "observe" : "enforce",
    action: failClosed ? "unavailable" : "allow",
    would_block: false,
    status: failClosed ? 503 : 200,
    reasons: ["decision_unavailable"],
    stats: { requests: 0, distinct_paths: 0 },
    retry_after: failClosed ? 1 : 0,
  };
  const response = failClosed
    ? Response.json(
        { error: "request_not_accepted" },
        { status: 503, headers: { "cache-control": "no-store", "retry-after": "1" } },
      )
    : null;
  return { decision, response, timing: { store_ms: null, store_ops: null } };
}

function emitTelemetry(
  log: (record: BrowtuxTelemetryRecord) => void,
  request: Request,
  site: string,
  mode: Mode | "invalid",
  decision: Decision,
  guardMs: number,
  guardLayer: GuardLayer,
  timing?: GuardTiming,
  configError?: boolean,
): void {
  try {
    const { pathname, host } = safePathname(request.url);
    const correlationId = sanitizeCorrelationId(request.headers.get("x-browtux-correlation-id"));
    const record: BrowtuxTelemetryRecord = {
      event: "browtux_decision",
      ts: new Date().toISOString(),
      site,
      mode,
      action: decision.action,
      would_block: decision.would_block,
      status: decision.status,
      reasons: decision.reasons,
      requests: decision.stats.requests,
      distinct_paths: decision.stats.distinct_paths,
      method: request.method,
      path: pathname,
      host,
      guard_ms: guardMs,
      guard_layer: guardLayer,
      ...(typeof timing?.store_ms === "number" ? { store_ms: timing.store_ms } : {}),
      ...(typeof timing?.store_ops === "number" ? { store_ops: timing.store_ops } : {}),
      ...(configError ? { config_error: true } : {}),
      ...(correlationId ? { correlation_id: correlationId } : {}),
    };
    log(record);
  } catch {
    // Telemetry failure must never alter a guard decision or break the application.
  }
}

export function createEspAtlasGuard(env: BrowtuxEnv = process.env, options: EspAtlasGuardOptions = {}): EspAtlasGuard {
  const log = options.log ?? defaultLog;
  const guardLayer: GuardLayer = options.guardLayer ?? "proxy";
  const siteLabel = (env.BROWTUX_SITE ?? "").trim() || "unconfigured";

  let mode: Mode | "invalid";
  try {
    mode = resolveMode(env.BROWTUX_MODE);
  } catch {
    // Unknown mode is always fail-closed (503); never fall back silently to observe.
    mode = "invalid";
    return {
      async inspect(request: Request) {
        const result = unavailableResult(mode);
        emitTelemetry(log, request, siteLabel, mode, result.decision, 0, guardLayer, result.timing, true);
        return result;
      },
    };
  }

  let inner: ReturnType<typeof createWebGuard>;
  try {
    const timeoutMs = resolveTimeoutMs(env.BROWTUX_TIMEOUT_MS);
    const bypass = (env.BROWTUX_VERCEL_BYPASS ?? "").trim();
    inner = createWebGuard({
      endpoint: (env.BROWTUX_ENDPOINT ?? "").trim(),
      site: (env.BROWTUX_SITE ?? "").trim(),
      key: env.BROWTUX_KEY ?? "",
      mode,
      timeoutMs,
      allowLoopbackHTTP: env.BROWTUX_ALLOW_LOOPBACK_HTTP === "1",
      vercelProtectionBypass: bypass.length > 0 ? bypass : undefined,
      identify: options.identify ?? resolveTrustedClientIp,
      fetch: options.fetch,
    });
  } catch {
    return {
      async inspect(request: Request) {
        const result = unavailableResult(mode);
        emitTelemetry(log, request, siteLabel, mode, result.decision, 0, guardLayer, result.timing, true);
        return result;
      },
    };
  }

  return {
    async inspect(request: Request) {
      const started = performance.now();
      const result = await inner.inspect(request);
      const guardMs = Math.max(0, Math.round(performance.now() - started));
      emitTelemetry(log, request, siteLabel, mode, result.decision, guardMs, guardLayer, result.timing);
      return result;
    },
  };
}

const cachedGuards = new Map<GuardLayer, { key: string; guard: EspAtlasGuard }>();

function secretFingerprint(value: string | undefined): string {
  return value ? createHash("sha256").update(value).digest("hex") : "";
}

function envCacheKey(env: BrowtuxEnv): string {
  // Never includes raw secret values in logs; digest ensures same-length key rotation invalidates cache.
  return [
    env.BROWTUX_ENDPOINT ?? "",
    env.BROWTUX_SITE ?? "",
    secretFingerprint(env.BROWTUX_KEY),
    env.BROWTUX_MODE ?? "",
    secretFingerprint(env.BROWTUX_VERCEL_BYPASS),
    env.BROWTUX_TIMEOUT_MS ?? "",
    env.BROWTUX_ALLOW_LOOPBACK_HTTP ?? "",
  ].join("\0");
}

export async function inspectEspAtlasRequest(
  request: Request,
  env: BrowtuxEnv = process.env,
  guardLayer: GuardLayer = "proxy",
): Promise<{ decision: Decision; response: Response | null; timing?: GuardTiming }> {
  const key = envCacheKey(env);
  let entry = cachedGuards.get(guardLayer);
  if (!entry || entry.key !== key) {
    entry = { key, guard: createEspAtlasGuard(env, { guardLayer }) };
    cachedGuards.set(guardLayer, entry);
  }
  return entry.guard.inspect(request);
}

/** Wraps a Next.js Route Handler to run browtux inspection in-region (iad1) before handler logic. */
export function withEspAtlasGuard<Args extends unknown[]>(
  handler: (request: Request, ...args: Args) => Response | Promise<Response>,
  env: BrowtuxEnv = process.env,
): (request: Request, ...args: Args) => Promise<Response> {
  return async (request: Request, ...args: Args) => {
    const { response } = await inspectEspAtlasRequest(request, env, "route_handler");
    if (response) return response;
    return handler(request, ...args);
  };
}
