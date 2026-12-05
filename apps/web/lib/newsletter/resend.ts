// The newsletter's mail adapter: Resend (owner's pick, 2026-11-30; SPEC-monetization.md §4). The key Vercel's Resend
// integration made is send-only (2026-12-01: GET /segments answered 401 restricted_api_key), so this adapter only sends:
// the double opt-in email (POST /emails) and the weekly digest (POST /emails/batch). Subscribers live in our own store
// (lib/newsletter/store.ts). The API key is a server-only Vercel env secret; nothing here runs in the browser and no
// email address is ever logged.

const DEFAULT_BASE = "https://api.resend.com";

export interface ResendConfig {
  apiKey: string;
  from: string;
  /** An owner-named mailbox replies go to (optional). */
  replyTo?: string;
  base?: string;
  fetch?: typeof fetch;
  /** Milliseconds between calls (the weekly digest's batch; Resend allows 10 requests/s per team). 0 = none. */
  paceMs?: number;
}

/** One email of a batch (Resend's POST /emails/batch item). */
export interface OutgoingEmail {
  from: string;
  to: string[];
  subject: string;
  text: string;
  html: string;
  reply_to?: string;
  headers?: Record<string, string>;
}

export function createResend(cfg: ResendConfig) {
  const base = (cfg.base ?? DEFAULT_BASE).replace(/\/+$/, "");
  const doFetch = cfg.fetch ?? fetch;

  async function call(method: string, path: string, body?: unknown, extra: Record<string, string> = {}): Promise<{ status: number; data: unknown }> {
    if (cfg.paceMs) await new Promise((r) => setTimeout(r, cfg.paceMs));
    try {
      const res = await doFetch(`${base}${path}`, {
        method,
        headers: { authorization: `Bearer ${cfg.apiKey}`, "content-type": "application/json", ...extra },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(10_000),
      });
      let data: unknown = null;
      try {
        data = await res.json();
      } catch {
        data = null;
      }
      return { status: res.status, data };
    } catch {
      return { status: 0, data: null };
    }
  }

  return {
    /** The double opt-in email (transactional; Resend Free allows 100 a day). True when Resend accepted it, or answered
     *  409 for its idempotency key: the hour's first email for this address exists (a repeat with other content, or one
     *  still in flight), so nothing new is sent. */
    async sendConfirmation(email: string, board: string, boardName: string, link: string, idempotencyKey: string): Promise<boolean> {
      const text = [
        `Confirm that you want an email when new firmware for ${boardName} appears on esp-atlas.`,
        "",
        `Confirm: ${link}`,
        "",
        "We send at most once a week, and only in weeks when this board gets new firmware. Every email has a one-click",
        "unsubscribe. If you did not ask for this, ignore this email: nothing is stored until you confirm.",
      ].join("\n");
      const html =
        `<p>Confirm that you want an email when new firmware for <strong>${escapeHtml(boardName)}</strong> appears on esp-atlas.</p>` +
        `<p><a href="${escapeHtml(link)}">Confirm my subscription</a></p>` +
        "<p>We send at most once a week, and only in weeks when this board gets new firmware. Every email has a one-click " +
        "unsubscribe. If you did not ask for this, ignore this email: nothing is stored until you confirm.</p>";
      const r = await call("POST", "/emails", {
        from: cfg.from,
        to: [email],
        subject: `Confirm: new firmware for ${boardName}`,
        text,
        html,
        tags: [{ name: "kind", value: "newsletter_confirm" }, { name: "board", value: board }],
        ...(cfg.replyTo ? { reply_to: cfg.replyTo } : {}),
      }, { "Idempotency-Key": idempotencyKey });
      return ok(r.status) || r.status === 409;
    },

    /** The weekly digest's emails, up to 100 in one call (SPEC-monetization.md §7). The idempotency key makes Resend
     *  ignore a repeat of the same batch within 24 hours. True when Resend accepted it; otherwise why (`failure`). */
    async sendBatch(emails: OutgoingEmail[], idempotencyKey: string): Promise<true | string> {
      const r = await call("POST", "/emails/batch", emails, { "Idempotency-Key": idempotencyKey });
      return ok(r.status) ? true : failure(r);
    },
  };
}

const ok = (status: number) => status >= 200 && status < 300;
const ERROR_CODE = /^[a-z_]{1,64}$/;

/** Why a Resend call failed, for the cron's reply: the HTTP status and Resend's error `name` when it is a plain code
 *  ({"statusCode":401,"message":"Missing API Key","name":"missing_api_key"}, probed 2026-12-01). Never the message or
 *  any other body value (a message may echo input), never the key. */
export function failure(r: { status: number; data: unknown }): string {
  if (r.status === 0) return "network error or timeout";
  if (ok(r.status)) return `HTTP ${r.status}, unexpected body`;
  const name = (r.data as { name?: unknown } | null)?.name;
  return `HTTP ${r.status}${typeof name === "string" && ERROR_CODE.test(name) ? ` ${name}` : ""}`;
}

function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
