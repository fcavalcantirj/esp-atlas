import { createFormGrants, type GrantBinding, type GrantResult } from "@browtux/web-guard/grants";
import { resolveTrustedClientIp, type BrowtuxEnv } from "./browtux.ts";

export const NEWSLETTER_GRANT_ACTION = "newsletter_signup";

export interface EspAtlasFormGrants {
  issue(request: Request, binding: GrantBinding): Promise<GrantResult>;
  consume(request: Request, token: string, binding: GrantBinding): Promise<GrantResult>;
}

export function newsletterGrantContext(board: { id: string; name: string; sig: string }): string {
  return `${board.id}\n${board.name}\n${board.sig}`;
}

export function createEspAtlasFormGrants(
  env: BrowtuxEnv = process.env,
  options: { fetch?: typeof fetch; identify?: (request: Request) => string | undefined } = {},
): EspAtlasFormGrants | null {
  try {
    const bypass = (env.BROWTUX_VERCEL_BYPASS ?? "").trim();
    return createFormGrants({
      endpoint: (env.BROWTUX_ENDPOINT ?? "").trim(), site: (env.BROWTUX_SITE ?? "").trim(),
      key: env.BROWTUX_KEY ?? "", timeoutMs: 1500,
      allowLoopbackHTTP: env.BROWTUX_ALLOW_LOOPBACK_HTTP === "1",
      vercelProtectionBypass: bypass || undefined,
      identify: options.identify ?? resolveTrustedClientIp, fetch: options.fetch,
    });
  } catch { return null; }
}

export function grantFailureResponse(result: GrantResult): Response {
  const status = result.status === "expired" ? 410 : result.status === "replayed" ? 409 :
    result.status === "limited" ? 429 : result.status === "invalid" ? 400 : 503;
  return Response.json({ error: `grant_${result.status}` }, { status, headers: {
    "cache-control": "private, no-store", ...(result.retryAfter ? { "retry-after": String(result.retryAfter) } : {}),
  }});
}
