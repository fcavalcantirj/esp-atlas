// Minimal browtux HTTP web-guard integration for esp-atlas ingress.
// Only pseudonymous metadata (site, method, pathname, HMAC client ID) is sent to the
// external Go decision service; bodies, query strings, cookies, and auth headers stay local.
import { ipAddress } from "@vercel/functions";
import { createWebGuard, type Decision, type Mode } from "@browtux/web-guard";

export const BROWTUX_MATCHER_PATTERN =
  "/((?!_next/static(?:/|$)|_next/image(?:/|$)|favicon\\.ico$|icon\\.svg$|og-default\\.png$|board-images/cardputer\\.avif$).*)";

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
const DEFAULT_TIMEOUT_MS = 1500;
const MAX_LOG_PATH_LEN = 128;

export interface BrowtuxEnv {
  [key: string]: string | undefined;
  BROWTUX_ENDPOINT?: string;
  BROWTUX_SITE?: string;
  BROWTUX_KEY?: string;
  BROWTUX_MODE?: string;
  BROWTUX_VERCEL_BYPASS?: string;
  BROWTUX_TIMEOUT_MS?: string;
  BROWTUX_ALLOW_LOOPBACK_HTTP?: string;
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
  config_error?: boolean;
  correlation_id?: string;
}

export interface EspAtlasGuardOptions {
  fetch?: typeof fetch;
  identify?: (request: Request) => string | undefined | Promise<string | undefined>;
  log?: (record: BrowtuxTelemetryRecord) => void;
}

export interface EspAtlasGuard {
  inspect(request: Request): Promise<{ decision: Decision; response: Response | null }>;
}

export function isExcludedStaticPath(pathname: string): boolean {
  return EXCLUDED_PATH_RE.test(pathname);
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

function unavailableResult(mode: Mode | "invalid"): { decision: Decision; response: Response | null } {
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
  return { decision, response };
}

function emitTelemetry(
  log: (record: BrowtuxTelemetryRecord) => void,
  request: Request,
  site: string,
  mode: Mode | "invalid",
  decision: Decision,
  guardMs: number,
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
        emitTelemetry(log, request, siteLabel, mode, result.decision, 0, true);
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
        emitTelemetry(log, request, siteLabel, mode, result.decision, 0, true);
        return result;
      },
    };
  }

  return {
    async inspect(request: Request) {
      const started = performance.now();
      const result = await inner.inspect(request);
      const guardMs = Math.max(0, Math.round(performance.now() - started));
      emitTelemetry(log, request, siteLabel, mode, result.decision, guardMs);
      return result;
    },
  };
}

let cachedKey: string | null = null;
let cachedGuard: EspAtlasGuard | null = null;

function envCacheKey(env: BrowtuxEnv): string {
  // Never includes the raw secret value in logs; used strictly in-memory for cache invalidation.
  return [
    env.BROWTUX_ENDPOINT ?? "",
    env.BROWTUX_SITE ?? "",
    String((env.BROWTUX_KEY ?? "").length),
    env.BROWTUX_MODE ?? "",
    String((env.BROWTUX_VERCEL_BYPASS ?? "").length),
    env.BROWTUX_TIMEOUT_MS ?? "",
    env.BROWTUX_ALLOW_LOOPBACK_HTTP ?? "",
  ].join("\0");
}

export async function inspectEspAtlasRequest(
  request: Request,
  env: BrowtuxEnv = process.env,
): Promise<{ decision: Decision; response: Response | null }> {
  const key = envCacheKey(env);
  if (!cachedGuard || cachedKey !== key) {
    cachedGuard = createEspAtlasGuard(env);
    cachedKey = key;
  }
  return cachedGuard.inspect(request);
}
