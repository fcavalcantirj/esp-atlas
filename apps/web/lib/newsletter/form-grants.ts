// Server-only esp-atlas adapter for browtux form grants. It forwards fixed
// bindings and HMAC digests only; bodies, email addresses and cookies stay local.
import { createHmac } from "node:crypto";

export const NEWSLETTER_GRANT_ACTION = "newsletter_signup";

type GrantStatus = "issued" | "accepted" | "invalid" | "expired" | "replayed" | "limited" | "unavailable";

interface GrantBinding {
  action: string;
  method: string;
  context: string;
}

interface GrantResult {
  status: GrantStatus;
  token?: string;
  expiresAt?: number;
  retryAfter?: number;
}

interface GrantEnv {
  [key: string]: string | undefined;
  BROWTUX_ENDPOINT?: string;
  BROWTUX_SITE?: string;
  BROWTUX_KEY?: string;
  BROWTUX_VERCEL_BYPASS?: string;
  BROWTUX_ALLOW_LOOPBACK_HTTP?: string;
}

export interface EspAtlasFormGrants {
  issue(request: Request, binding: GrantBinding): Promise<GrantResult>;
  consume(request: Request, token: string, binding: GrantBinding): Promise<GrantResult>;
}

const STATUSES = new Set<GrantStatus>(["issued", "accepted", "invalid", "expired", "replayed", "limited", "unavailable"]);
const ID = /^[a-zA-Z0-9_-]{1,64}$/;
const TOKEN = /^[A-Za-z0-9_.-]{80,2048}$/;

export function newsletterGrantContext(board: { id: string; name: string; sig: string }): string {
  return `${board.id}\n${board.name}\n${board.sig}`;
}

function trustedClientIp(request: Request): string | undefined {
  // Vercel overwrites x-real-ip at the public ingress. Never use caller-appended
  // x-forwarded-for for this budget identity.
  const value = request.headers.get("x-real-ip")?.trim();
  return value && value.length <= 512 ? value : undefined;
}

export function createEspAtlasFormGrants(
  env: GrantEnv = process.env,
  options: { fetch?: typeof fetch; identify?: (request: Request) => string | undefined | Promise<string | undefined> } = {},
): EspAtlasFormGrants | null {
  try {
    const endpoint = new URL((env.BROWTUX_ENDPOINT ?? "").trim());
    const local = ["127.0.0.1", "[::1]", "localhost"].includes(endpoint.hostname);
    const site = (env.BROWTUX_SITE ?? "").trim();
    const key = env.BROWTUX_KEY ?? "";
    const bypass = (env.BROWTUX_VERCEL_BYPASS ?? "").trim();
    if ((endpoint.protocol !== "https:" && !(env.BROWTUX_ALLOW_LOOPBACK_HTTP === "1" && local && endpoint.protocol === "http:")) ||
      endpoint.username || endpoint.password || endpoint.search || endpoint.hash || !ID.test(site) || key.length < 32 ||
      (bypass !== "" && !/^[\x21-\x7e]{1,4096}$/.test(bypass))) return null;

    const transport = options.fetch ?? globalThis.fetch;
    const identify = options.identify ?? trustedClientIp;
    const digest = (label: string, value: string) => createHmac("sha256", key)
      .update(`${label}\n${site}\n${value}`).digest("hex");
    const unavailable = (): GrantResult => ({ status: "unavailable", retryAfter: 1 });

    async function call(operation: "issue" | "consume", request: Request, binding: GrantBinding, token?: string): Promise<GrantResult> {
      try {
        if (!binding || !ID.test(binding.action) || !ID.test(binding.method) || binding.method !== binding.method.toUpperCase() ||
          typeof binding.context !== "string" || binding.context.length < 1 || binding.context.length > 512 ||
          (operation === "consume" && (typeof token !== "string" || !TOKEN.test(token)))) return { status: "invalid" };
        const identity = await identify(request);
        if (typeof identity !== "string" || identity.length < 1 || identity.length > 512) return unavailable();
        const response = await transport(endpoint.href, {
          method: "POST", redirect: "error", cache: "no-store", signal: AbortSignal.timeout(1500),
          headers: {
            authorization: `Bearer ${key}`, "content-type": "application/json",
            ...(bypass ? { "x-vercel-protection-bypass": bypass } : {}),
          },
          body: JSON.stringify({
            operation, site, action: binding.action, method: binding.method,
            session: digest("browtux-grant-session-v1", identity),
            context: digest("browtux-grant-context-v1", binding.context),
            ...(token ? { token } : {}),
          }),
        });
        const raw = await response.text();
        if (raw.length > 4096) return unavailable();
        const value = JSON.parse(raw) as Record<string, unknown>;
        if (!value || !STATUSES.has(value.status as GrantStatus) ||
          (value.retry_after !== undefined && (!Number.isInteger(value.retry_after) || (value.retry_after as number) < 1 || (value.retry_after as number) > 86400))) {
          return unavailable();
        }
        const expected = response.status === 201 ? "issued" : response.status === 200 ? "accepted" :
          response.status === 400 ? "invalid" : response.status === 409 ? "replayed" : response.status === 410 ? "expired" :
            response.status === 429 ? "limited" : response.status === 503 ? "unavailable" : "";
        if (value.status !== expected) return unavailable();
        if (value.status === "issued" && (typeof value.token !== "string" || !TOKEN.test(value.token) || !Number.isInteger(value.expires_at))) {
          return unavailable();
        }
        return {
          status: value.status as GrantStatus,
          ...(typeof value.token === "string" ? { token: value.token, expiresAt: value.expires_at as number } : {}),
          ...(typeof value.retry_after === "number" ? { retryAfter: value.retry_after } : {}),
        };
      } catch {
        return unavailable();
      }
    }

    return {
      issue: (request, binding) => call("issue", request, binding),
      consume: (request, token, binding) => call("consume", request, binding, token),
    };
  } catch {
    return null;
  }
}

export function grantFailureResponse(result: GrantResult): Response {
  const status = result.status === "expired" ? 410 : result.status === "replayed" ? 409 :
    result.status === "limited" ? 429 : result.status === "invalid" ? 400 : 503;
  return Response.json({ error: `grant_${result.status}` }, { status, headers: {
    "cache-control": "private, no-store", ...(result.retryAfter ? { "retry-after": String(result.retryAfter) } : {}),
  }});
}
