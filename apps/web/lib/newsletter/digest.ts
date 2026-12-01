// The weekly "new firmware for your board" digest, sent from Vercel with the site's one Resend key (SPEC-monetization.md
// §7; owner, 2026-12-01: "no second Resend key, ever"). A Vercel Cron calls app/api/cron/newsletter-digest/route.ts,
// which wires this module to the deployed recipes-seen file and the served catalog. Deterministic, no LLM: the same
// week gives the same emails, byte for byte the Python preview's (scripts/newsletter_digest.py).
import { timingSafeEqual } from "node:crypto";
import { newsletterConfig } from "./handlers.ts";
import { createResend, ProviderError, TOPIC_PREFIX, type BroadcastSummary, type DraftBroadcast } from "./resend.ts";

export const DIGEST_SITE = "https://esp-atlas.com";
const UNSUBSCRIBE = "{{{RESEND_UNSUBSCRIBE_URL}}}";
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const DAY_MS = 86_400_000;

export interface Week {
  /** The Monday (UTC) of the run's week: the marker in every Broadcast's name. */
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

export function broadcastName(week: Week, board: string): string {
  return `digest ${week.key} ${TOPIC_PREFIX}${board}`;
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

function earliest(items: BroadcastSummary[]): BroadcastSummary {
  return [...items].sort((a, b) => byCodePoint(a.created_at ?? "", b.created_at ?? "") || byCodePoint(a.id, b.id))[0];
}

/** Send this week's Broadcast for one board at most once. The name is the marker: a non-draft with it means sent;
 *  otherwise every run makes a draft, and all runs send the earliest-created draft of that name, which Resend sends
 *  once (a non-draft refuses another send); a run's own draft that is not the earliest is deleted. */
async function sendOnce(resend: Resend, draft: DraftBroadcast): Promise<"sent" | "already"> {
  const named = async () => (await resend.broadcasts()).filter((b) => b.name === draft.name);
  if ((await named()).some((b) => b.status !== "draft")) return "already";
  const mine = await resend.createDraft(draft);
  const same = await named();
  if (same.some((b) => b.status !== "draft")) {
    await resend.removeDraft(mine);
    return "already";
  }
  const canonical = same.length > 0 ? earliest(same).id : mine;
  if (canonical !== mine) await resend.removeDraft(mine);
  const send = await resend.sendBroadcast(canonical);
  if (send === true) return "sent";
  if ((await named()).some((b) => b.status !== "draft")) return "already";     // another run sent it first
  throw new ProviderError(`send refused for ${draft.name}`, send);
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
  const resend = createResend({ apiKey: cfg.apiKey, from: cfg.from, base: cfg.base, fetch: req.fetch, paceMs: req.paceMs ?? 120 });
  try {
    const segment = await resend.segmentId();
    const topics = await resend.topicIds();
    const boards = Object.keys(digests);
    if (req.dryRun) {
      const sentNames = new Set((await resend.broadcasts()).filter((b) => b.status !== "draft").map((b) => b.name));
      const plan = boards.map((board) => ({ board, subject: composeDigest(board, digests[board]).subject,
        firmware: digests[board].firmware.map((f) => f.id), topic: topics.has(board), already_sent: sentNames.has(broadcastName(week, board)) }));
      return { status: 200, body: { week: week.key, since: week.since, until: week.until, segment: Boolean(segment), plan } };
    }
    const sent: string[] = [];
    const skipped: { board: string; why: string }[] = [];
    const errors: { board: string; error: string }[] = [];
    if (!segment) {
      return { status: 200, body: { week: week.key, sent, skipped: boards.map((board) => ({ board, why: "no segment" })), errors } };
    }
    for (const board of boards) {
      const topic = topics.get(board);
      if (!topic) {
        skipped.push({ board, why: "no topic" });
        continue;
      }
      const mail = composeDigest(board, digests[board]);
      const draft: DraftBroadcast = { name: broadcastName(week, board), segment_id: segment, topic_id: topic, from: cfg.from,
        subject: mail.subject, text: mail.text, html: mail.html, ...(cfg.replyTo ? { reply_to: [cfg.replyTo] } : {}) };
      try {
        if ((await sendOnce(resend, draft)) === "sent") sent.push(board);
        else skipped.push({ board, why: "already sent this week" });
      } catch (e) {
        if (!(e instanceof ProviderError)) throw e;
        errors.push({ board, error: e.message });
      }
    }
    return { status: errors.length > 0 ? 502 : 200, body: { week: week.key, sent, skipped, errors } };
  } catch (e) {
    if (e instanceof ProviderError) return { status: 502, body: { week: week.key, error: e.message } };
    throw e;
  }
}
