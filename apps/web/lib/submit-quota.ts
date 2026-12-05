// Shared five-attempt rolling hour. Only this server module sees the store credentials.
import { createHmac, randomUUID } from "node:crypto";

const LIMIT = 5;
const WINDOW_MS = 3_600_000;

// TIME, prune, count, insert and expiry run atomically on the same Redis primary.
// Only admitted attempts are stored, so each sorted set has at most LIMIT members.
export const SUBMISSION_QUOTA_SCRIPT = `
local time = redis.call('TIME')
local now = tonumber(time[1]) * 1000 + math.floor(tonumber(time[2]) / 1000)
local window = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return {0, math.max(1, tonumber(oldest[2]) + window - now)}
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window)
return {1, 0}
`;

type Quota = { status: "allowed" } | { status: "limited"; retryAfter: number } | { status: "unavailable" };
type Config = { url?: string; token?: string };

export async function takeSubmissionSlot(ip: string, secret: string, cfg: Config, doFetch = fetch): Promise<Quota> {
  const unavailable: Quota = { status: "unavailable" };
  try {
    if (!cfg.url || !cfg.token?.trim() || !secret || !ip) return unavailable;
    const url = new URL(cfg.url);
    if (url.protocol !== "https:" || url.username || url.password || url.search || url.hash || url.pathname !== "/") return unavailable;
    const digest = createHmac("sha256", secret).update(`esp-atlas:submission-quota:v1\n${ip}`).digest("hex");
    const response = await doFetch(url.href, {
      method: "POST", redirect: "error", cache: "no-store",
      headers: { authorization: `Bearer ${cfg.token}`, "content-type": "application/json" },
      body: JSON.stringify(["EVAL", SUBMISSION_QUOTA_SCRIPT, "1", `submit:quota:v1:${digest}`, String(LIMIT), String(WINDOW_MS), randomUUID()]),
      signal: AbortSignal.timeout(3_000),
    });
    if (!response.ok) return unavailable;
    const data: unknown = await response.json();
    if (!data || typeof data !== "object" || "error" in data || !("result" in data)) return unavailable;
    const result = data.result;
    if (!Array.isArray(result) || result.length !== 2) return unavailable;
    if (result[0] === 1 && result[1] === 0) return { status: "allowed" };
    if (result[0] === 0 && Number.isSafeInteger(result[1]) && result[1] > 0 && result[1] <= WINDOW_MS) {
      return { status: "limited", retryAfter: Math.ceil(result[1] / 1000) };
    }
    return unavailable;
  } catch {
    // No details from fetch, credentials, IPs or provider errors reach the response.
    // A timeout may have consumed a slot. Never retry into an independent local bucket.
    return unavailable;
  }
}
