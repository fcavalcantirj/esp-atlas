// The newsletter's provider adapter: Resend (owner's pick, 2026-11-30; SPEC-monetization.md §4). Shapes follow Resend's
// published OpenAPI (https://resend.com/openapi.json). One segment holds every subscriber (Resend Free allows 3), one
// Topic per board scopes the weekly Broadcast, and a Topic Resend refuses (its Free-plan Topic limit is unpublished)
// subscribes nobody: fail closed. The API key is a server-only Vercel env secret; nothing here runs in the browser and
// no email address is ever logged.

export const SEGMENT_NAME = "esp-atlas newsletter";
export const TOPIC_PREFIX = "board:";
const DEFAULT_BASE = "https://api.resend.com";

export interface ResendConfig {
  apiKey: string;
  from: string;
  /** An owner-named mailbox replies go to (optional). */
  replyTo?: string;
  base?: string;
  fetch?: typeof fetch;
}

export type SubscribeResult = { ok: true } | { ok: false; reason: "topic_refused" | "provider_error" };

interface Named {
  id: string;
  name: string;
}

export function createResend(cfg: ResendConfig) {
  const base = (cfg.base ?? DEFAULT_BASE).replace(/\/+$/, "");
  const doFetch = cfg.fetch ?? fetch;

  async function call(method: string, path: string, body?: unknown): Promise<{ status: number; data: unknown }> {
    try {
      const res = await doFetch(`${base}${path}`, {
        method,
        headers: { authorization: `Bearer ${cfg.apiKey}`, "content-type": "application/json" },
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

  const ok = (status: number) => status >= 200 && status < 300;

  /** Every item of a Resend list endpoint, following `has_more` / `after`. Null on any failure. */
  async function listAll(path: string): Promise<Named[] | null> {
    const out: Named[] = [];
    let after = "";
    for (let page = 0; page < 50; page++) {
      const r = await call("GET", `${path}?limit=100${after ? `&after=${encodeURIComponent(after)}` : ""}`);
      const d = r.data as { data?: Named[]; has_more?: boolean } | null;
      if (!ok(r.status) || !d || !Array.isArray(d.data)) return null;
      out.push(...d.data);
      if (!d.has_more || d.data.length === 0) return out;
      after = d.data[d.data.length - 1].id;
    }
    return null;
  }

  async function findOrCreate(path: string, name: string, create: Record<string, unknown>): Promise<{ id?: string; refused?: boolean }> {
    const items = await listAll(path);
    if (items === null) return {};
    const found = items.find((x) => x.name === name);
    if (found) return { id: found.id };
    const r = await call("POST", path, { name, ...create });
    const id = (r.data as { id?: string } | null)?.id;
    if (ok(r.status) && id) return { id };
    return { refused: r.status >= 400 && r.status < 500 && r.status !== 401 && r.status !== 403 };
  }

  return {
    /** Add a confirmed subscriber to the board's topic (creating segment and topic on first use). */
    async subscribe(email: string, board: string): Promise<SubscribeResult> {
      const seg = await findOrCreate("/segments", SEGMENT_NAME, {});
      if (!seg.id) return { ok: false, reason: "provider_error" };
      const topic = await findOrCreate("/topics", `${TOPIC_PREFIX}${board}`, {
        default_subscription: "opt_out",
        visibility: "public",
        description: `New firmware for ${board} on esp-atlas.com`,
      });
      if (!topic.id) return { ok: false, reason: topic.refused ? "topic_refused" : "provider_error" };
      const optIn = [{ id: topic.id, subscription: "opt_in" }];
      const created = await call("POST", "/contacts", { email, unsubscribed: false, segments: [seg.id], topics: optIn });
      if (ok(created.status)) return { ok: true };
      // Already a contact (Resend addresses contacts by id or email): re-subscribe them, add the segment and the topic.
      const who = encodeURIComponent(email);
      const existing = await call("GET", `/contacts/${who}`);
      if (!ok(existing.status)) return { ok: false, reason: "provider_error" };
      const steps = [
        await call("PATCH", `/contacts/${who}`, { unsubscribed: false }),
        await call("POST", `/contacts/${who}/segments/${encodeURIComponent(seg.id)}`),
        await call("PATCH", `/contacts/${who}/topics`, { topics: optIn }),
      ];
      return steps.every((s) => ok(s.status)) ? { ok: true } : { ok: false, reason: "provider_error" };
    },

    /** The double opt-in email (transactional; Resend Free allows 100 a day). True when Resend accepted it. */
    async sendConfirmation(email: string, board: string, boardName: string, link: string): Promise<boolean> {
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
      });
      return ok(r.status);
    },
  };
}

function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
