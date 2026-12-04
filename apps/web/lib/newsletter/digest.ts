// The weekly "new firmware for your board" digest, sent from Vercel with the site's one Resend key (SPEC-monetization.md
// §7; owner, 2026-12-01: "no second Resend key, ever"; that key is send-only). A Vercel Cron calls
// app/api/cron/newsletter-digest/route.ts, which wires this module to the deployed recipes-seen file and the served
// catalog. Each confirmed subscriber of a board with new firmware gets one email (POST /emails/batch) with its own
// one-click unsubscribe; our store's marker per week, board and subscriber means never twice. Deterministic, no LLM:
// the same week gives the same emails, byte for byte the Python preview's (scripts/newsletter_digest.py) but for the
// unsubscribe link each recipient gets in place of the placeholder.
import { createHash, timingSafeEqual } from "node:crypto";
import { newsletterConfig, type NewsletterConfig } from "./handlers.ts";
import { createResend, type OutgoingEmail } from "./resend.ts";
import { createStore, StoreError, type SubscriberStore } from "./store.ts";
import { signUnsubscribeToken } from "./token.ts";

export const DIGEST_SITE = "https://esp-atlas.com";
// The placeholder compose() leaves for each recipient's own unsubscribe link (the Python preview's, kept for byte parity).
const UNSUBSCRIBE = "{{{RESEND_UNSUBSCRIBE_URL}}}";
const BATCH = 100;               // Resend's POST /emails/batch limit
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const DAY_MS = 86_400_000;

export interface Week {
  /** The Monday (UTC) of the run's week: the key of every marker in the store. */
  key: string;
  /** First-seen dates in [since, until) are this week's. */
  since: string;
  until: string;
}

export interface DigestCatalog {
  recipes: { id: string; board: string; firmware: string; status: string }[];
  boards: { id: string; name: string }[];
  firmware: { id: string; name: string }[];
}

export interface Digest {
  board_name: string;
  firmware: { id: string; name: string; status: string }[];
}

const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10);

/** The week of `now`: its Monday (UTC) and the seven days before it. Any day of that week gives the same window. */
export function digestWeek(now: Date): Week {
  const day = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  const monday = day - ((new Date(day).getUTCDay() + 6) % 7) * DAY_MS;
  return { key: iso(monday), since: iso(monday - 7 * DAY_MS), until: iso(monday) };
}

/** docs/telemetry/recipes-seen.json's recipes map, or null when the value is not exactly that shape. */
export function parseSeen(value: unknown): Record<string, string> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const { version, recipes } = value as { version?: unknown; recipes?: unknown };
  if (version !== 1 || !recipes || typeof recipes !== "object" || Array.isArray(recipes)) return null;
  for (const v of Object.values(recipes)) if (typeof v !== "string" || !DATE.test(v)) return null;
  return recipes as Record<string, string>;
}

const byCodePoint = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);

/** {board: digest} for the served recipes (the catalog's list: quarantined ones are not in it) first seen in the
 *  week, build-target excluded, boards in id order, firmware by name: the Python preview's rule. */
export function buildDigests(seen: Record<string, string>, catalog: DigestCatalog, week: Week): Record<string, Digest> {
  const boardName = new Map(catalog.boards.map((b) => [b.id, b.name]));
  const fwName = new Map(catalog.firmware.map((f) => [f.id, f.name]));
  const found = new Map<string, Map<string, string>>();
  for (const r of catalog.recipes) {
    const first = seen[r.id];
    if (!first || first < week.since || first >= week.until) continue;
    if (!r.status || r.status === "build-target" || !boardName.has(r.board) || !r.firmware) continue;
    if (!found.has(r.board)) found.set(r.board, new Map());
    found.get(r.board)!.set(r.firmware, r.status);
  }
  const out: Record<string, Digest> = {};
  for (const board of [...found.keys()].sort(byCodePoint)) {
    const firmware = [...found.get(board)!].map(([id, status]) => ({ id, name: fwName.get(id) ?? id, status }));
    firmware.sort((a, b) => byCodePoint(a.name.toLowerCase(), b.name.toLowerCase()) || byCodePoint(a.id, b.id));
    out[board] = { board_name: boardName.get(board)!, firmware };
  }
  return out;
}

/** Python's html.escape(s, quote=True). */
function escape(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");
}

/** Subject, text and HTML for one board: scripts/newsletter_digest.py compose(), byte for byte. */
export function composeDigest(board: string, digest: Digest): { subject: string; text: string; html: string } {
  const name = digest.board_name;
  const fws = digest.firmware;
  const shown = fws.slice(0, 3).map((f) => f.name).join(", ") + (fws.length > 3 ? ` and ${fws.length - 3} more` : "");
  const page = `${DIGEST_SITE}/parts/${board}`;
  const lines = [`New this week on esp-atlas for ${name}:`, "",
    ...fws.map((f) => `- ${f.name} (trust tier: ${f.status}) ${DIGEST_SITE}/firmware/${f.id}`),
    "", `Every firmware for ${name}, with how to flash it: ${page}`, "",
    `You get this because you confirmed it for this board. One click to stop: ${UNSUBSCRIBE}`];
  const items = fws.map((f) => `<li><a href="${DIGEST_SITE}/firmware/${escape(f.id)}">${escape(f.name)}</a> ` +
    `(trust tier: ${escape(f.status)})</li>`).join("");
  const html = `<p>New this week on esp-atlas for <strong>${escape(name)}</strong>:</p><ul>${items}</ul>` +
    `<p><a href="${page}">Every firmware for ${escape(name)}, with how to flash it</a></p>` +
    `<p>You get this because you confirmed it for this board. <a href="${UNSUBSCRIBE}">Unsubscribe</a></p>`;
  return { subject: `New firmware for ${name}: ${shown}`, text: lines.join("\n"), html };
}

/** Vercel's way: the cron request carries `Authorization: Bearer <CRON_SECRET>`. Unset or short secret: nobody. */
export function cronAuthorized(env: Record<string, string | undefined>, authorization: string | null): boolean {
  const secret = env.CRON_SECRET;
  if (!secret || secret.length < 16 || authorization === null) return false;
  const want = Buffer.from(`Bearer ${secret}`);
  const got = Buffer.from(authorization);
  return got.length === want.length && timingSafeEqual(got, want);
}

type Resend = ReturnType<typeof createResend>;

/** One recipient's email: the board's digest with that recipient's unsubscribe link, in the body and in the RFC 8058
 *  headers (a mail client's one-click POST goes to the API route; the body link opens a one-button page). */
function personal(cfg: NewsletterConfig, mail: { subject: string; text: string; html: string }, to: string, token: string): OutgoingEmail {
  const page = `${cfg.siteUrl}/newsletter/unsubscribe?t=${token}`;
  return {
    from: cfg.from, to: [to], subject: mail.subject,
    text: mail.text.split(UNSUBSCRIBE).join(page),
    html: mail.html.split(UNSUBSCRIBE).join(escape(page)),
    ...(cfg.replyTo ? { reply_to: cfg.replyTo } : {}),
    headers: { "List-Unsubscribe": `<${cfg.siteUrl}/api/newsletter/unsubscribe?t=${token}>`,
      "List-Unsubscribe-Post": "List-Unsubscribe=One-Click" },
  };
}

/** This week's emails for one board: claim each subscriber (a run that loses the claim skips them), send in batches,
 *  give back the claims of a refused batch so a later run sends them. */
async function sendBoard(cfg: NewsletterConfig, store: SubscriberStore, resend: Resend, week: Week, board: string, digest: Digest):
    Promise<{ recipients: number; skip?: string; failed?: string }> {
  const ids = await store.subscribers(board);
  if (ids.length === 0) return { recipients: 0, skip: "no subscribers" };
  const mine: string[] = [];
  for (const id of ids) if (await store.claim(week.key, board, id)) mine.push(id);
  if (mine.length === 0) return { recipients: 0, skip: "already sent this week" };
  let emails: Map<string, string>;
  try {
    emails = await store.emails(mine);
  } catch (e) {
    await store.release(week.key, board, mine).catch(() => undefined);
    throw e;
  }
  const gone = mine.filter((id) => !emails.has(id));                 // unsubscribed between the list and now
  if (gone.length > 0) await store.release(week.key, board, gone);
  const ready = mine.filter((id) => emails.has(id));
  if (ready.length === 0) return { recipients: 0, skip: "no subscribers" };
  const mail = composeDigest(board, digest);
  let recipients = 0;
  let failed: string | undefined;
  for (let i = 0; i < ready.length; i += BATCH) {
    const chunk = ready.slice(i, i + BATCH);
    const batch = chunk.map((id) => personal(cfg, mail, emails.get(id)!, signUnsubscribeToken({ id, board }, cfg.secret)));
    const key = `digest-${week.key}-${board}-${createHash("sha256").update(chunk.join(",")).digest("hex").slice(0, 32)}`;
    const r = await resend.sendBatch(batch, key);
    if (r === true) {
      recipients += chunk.length;
    } else {
      await store.release(week.key, board, chunk);
      failed = r;
    }
  }
  return { recipients, failed };
}

export interface DigestRequest {
  env: Record<string, string | undefined>;
  authorization: string | null;
  dryRun: boolean;
  now: Date;
  loadSeen: () => Record<string, string> | null;
  loadCatalog: () => Promise<DigestCatalog | null>;
  fetch?: typeof fetch;
  /** Milliseconds between Resend calls; Resend allows 10 requests/s per team, shared with signups. */
  paceMs?: number;
}

export interface DigestReply {
  status: number;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  body: Record<string, any>;
}

/** The cron route's whole behaviour (SPEC-monetization.md §7), with its inputs injected. */
export async function handleDigest(req: DigestRequest): Promise<DigestReply> {
  if (req.env.VERCEL_ENV !== "production") return { status: 404, body: { error: "not found" } };
  if (!cronAuthorized(req.env, req.authorization)) return { status: 401, body: { error: "unauthorized" } };
  const cfg = newsletterConfig(req.env);
  if (!cfg) return { status: 503, body: { error: "newsletter off" } };
  const seen = req.loadSeen();
  if (!seen) return { status: 503, body: { error: "no recipes-seen file in this deployment" } };
  const catalog = await req.loadCatalog();
  if (!catalog) return { status: 503, body: { error: "catalog unavailable" } };

  const week = digestWeek(req.now);
  const digests = buildDigests(seen, catalog, week);
  const boards = Object.keys(digests);
  const resend = createResend({ apiKey: cfg.apiKey, from: cfg.from, base: cfg.base, fetch: req.fetch, paceMs: req.paceMs ?? 120 });
  const store = createStore({ url: cfg.store.url, token: cfg.store.token, secret: cfg.secret, fetch: req.fetch });
  try {
    if (req.dryRun) {
      const plan = [];
      for (const board of boards) {
        const ids = await store.subscribers(board);
        plan.push({ board, subject: composeDigest(board, digests[board]).subject, firmware: digests[board].firmware.map((f) => f.id),
          subscribers: ids.length, already_sent: await store.claimed(week.key, board, ids) });
      }
      return { status: 200, body: { week: week.key, since: week.since, until: week.until, store_subscribers: await store.count(), plan } };
    }
    const sent: { board: string; recipients: number }[] = [];
    const skipped: { board: string; why: string }[] = [];
    const errors: { board: string; error: string }[] = [];
    for (const board of boards) {
      const r = await sendBoard(cfg, store, resend, week, board, digests[board]);
      if (r.recipients > 0) sent.push({ board, recipients: r.recipients });
      if (r.failed) errors.push({ board, error: `resend: batch (${r.failed})` });
      else if (r.skip) skipped.push({ board, why: r.skip });
    }
    return { status: errors.length > 0 ? 502 : 200, body: { week: week.key, sent, skipped, errors } };
  } catch (e) {
    if (e instanceof StoreError) return { status: 502, body: { week: week.key, error: e.message } };
    throw e;
  }
}
