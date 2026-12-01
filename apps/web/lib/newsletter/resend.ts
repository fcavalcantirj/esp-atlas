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
  /** Milliseconds between calls (the weekly digest's batch; Resend allows 10 requests/s per team). 0 = none. */
  paceMs?: number;
}

export type SubscribeResult = { ok: true } | { ok: false; reason: "topic_refused" | "provider_error" };

interface Named {
  id: string;
  name: string;
}

/** A Broadcast as Resend lists it (GET /broadcasts). */
export interface BroadcastSummary {
  id: string;
  name?: string;
  status?: string;
  created_at?: string;
}

export interface DraftBroadcast {
  name: string;
  segment_id: string;
  topic_id: string;
  from: string;
  subject: string;
  text: string;
  html: string;
  reply_to?: string[];
}

export function createResend(cfg: ResendConfig) {
  const base = (cfg.base ?? DEFAULT_BASE).replace(/\/+$/, "");
  const doFetch = cfg.fetch ?? fetch;

  async function call(method: string, path: string, body?: unknown): Promise<{ status: number; data: unknown }> {
    if (cfg.paceMs) await new Promise((r) => setTimeout(r, cfg.paceMs));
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

  /** Every item of a Resend list endpoint, following `has_more` / `after`; on failure, what failed (`failure`). */
  async function list<T extends { id: string } = Named>(path: string): Promise<T[] | string> {
    const out: T[] = [];
    let after = "";
    for (let page = 0; page < 50; page++) {
      const r = await call("GET", `${path}?limit=100${after ? `&after=${encodeURIComponent(after)}` : ""}`);
      const d = r.data as { data?: T[]; has_more?: boolean } | null;
      if (!ok(r.status) || !d || !Array.isArray(d.data)) return failure(r);
      out.push(...d.data);
      if (!d.has_more || d.data.length === 0) return out;
      after = d.data[d.data.length - 1].id;
    }
    return "more than 50 pages";
  }

  /** `list`, null on any failure (the signup path answers a plain provider_error). */
  async function listAll<T extends { id: string } = Named>(path: string): Promise<T[] | null> {
    const items = await list<T>(path);
    return typeof items === "string" ? null : items;
  }

  async function findOrCreate(path: string, name: string, create: Record<string, unknown>): Promise<{ id?: string; refused?: boolean }> {
    const items = await listAll<Named>(path);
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

    // The weekly digest (SPEC-monetization.md §7). It only reads segments and topics (a board nobody confirmed has no
    // topic and gets no email) and writes Broadcasts. A provider failure throws ProviderError.
    async segmentId(): Promise<string | null> {
      const items = await list<Named>("/segments");
      if (typeof items === "string") throw new ProviderError("segments", items);
      return items.find((x) => x.name === SEGMENT_NAME)?.id ?? null;
    },
    async topicIds(): Promise<Map<string, string>> {
      const items = await list<Named>("/topics");
      if (typeof items === "string") throw new ProviderError("topics", items);
      return new Map(items.filter((t) => t.name?.startsWith(TOPIC_PREFIX)).map((t) => [t.name.slice(TOPIC_PREFIX.length), t.id]));
    },
    async broadcasts(): Promise<BroadcastSummary[]> {
      const items = await list<BroadcastSummary>("/broadcasts");
      if (typeof items === "string") throw new ProviderError("broadcasts", items);
      return items;
    },
    async createDraft(b: DraftBroadcast): Promise<string> {
      const r = await call("POST", "/broadcasts", { ...b, send: false });
      const id = (r.data as { id?: string } | null)?.id;
      if (!ok(r.status) || !id) throw new ProviderError("create", failure(r));
      return id;
    },
    /** True when Resend accepted the send; otherwise what it answered (`failure`): another run may have sent it. */
    async sendBroadcast(id: string): Promise<true | string> {
      const r = await call("POST", `/broadcasts/${encodeURIComponent(id)}/send`, {});
      return ok(r.status) ? true : failure(r);
    },
    async removeDraft(id: string): Promise<boolean> {
      return ok((await call("DELETE", `/broadcasts/${encodeURIComponent(id)}`)).status);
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

export class ProviderError extends Error {
  constructor(what: string, detail?: string) {
    super(`resend: ${what}${detail ? ` (${detail})` : ""}`);
  }
}

function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
