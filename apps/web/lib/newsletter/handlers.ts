// Newsletter signup and confirmation (SPEC-monetization.md §4), as pure functions the two Next routes wrap
// (app/api/newsletter/route.ts, app/api/newsletter/confirm/route.ts, app/api/newsletter/unsubscribe/route.ts). Signup
// stores nothing: it mails a signed link. Confirm stores the subscriber in our own store (lib/newsletter/store.ts; the
// Resend key is send-only). Unsubscribe removes one board. The address is never logged; errors name a reason, never
// the input.
import { createHmac } from "node:crypto";
import { BOARD_ID, signConfirmToken, validEmail, verifyBoard, verifyConfirmToken, verifyUnsubscribeToken } from "./token.ts";

export interface NewsletterConfig {
  apiKey: string;
  secret: string;
  from: string;
  siteUrl: string;
  replyTo?: string;
  base?: string;
  /** The subscriber store (Upstash Redis REST, set by Vercel's Upstash integration). */
  store: { url: string; token: string };
}

export interface Mailer {
  /** `idempotencyKey`: Resend sends one email per key (kept 24 h), see confirmKey. */
  sendConfirmation(email: string, board: string, boardName: string, link: string, idempotencyKey: string): Promise<boolean>;
}

export interface Subscribers {
  subscribe(email: string, board: string): Promise<boolean>;
  unsubscribe(id: string, board: string): Promise<boolean>;
}

/** The feature's server config, or null (feature off: no form renders) unless the owner set the Resend key, a signing
 * secret of 16+ characters, a sender and the subscriber store. On Vercel it runs in Production only (VERCEL_ENV), so a
 * preview never sends. RESEND_API_BASE exists for the test suite's fake provider. */
export function newsletterConfig(env: Record<string, string | undefined>): NewsletterConfig | null {
  if (env.VERCEL_ENV && env.VERCEL_ENV !== "production") return null;
  const apiKey = env.RESEND_API_KEY?.trim();
  const secret = env.NEWSLETTER_SIGNING_SECRET?.trim();
  const from = env.NEWSLETTER_FROM?.trim();
  const storeUrl = env.KV_REST_API_URL?.trim();
  const storeToken = env.KV_REST_API_TOKEN?.trim();
  if (!apiKey || !secret || secret.length < 16 || !from || !from.includes("@")) return null;
  if (!storeToken || !storeUrl || !/^https?:\/\/[^\s]+$/.test(storeUrl)) return null;
  const siteUrl = (env.NEWSLETTER_SITE_URL || env.NEXT_PUBLIC_SITE_URL || "https://esp-atlas.com").replace(/\/+$/, "");
  const replyTo = validEmail(env.NEWSLETTER_REPLY_TO?.trim()) ? env.NEWSLETTER_REPLY_TO!.trim() : undefined;
  return { apiKey, secret, from, siteUrl, replyTo, base: env.RESEND_API_BASE?.trim() || undefined,
    store: { url: storeUrl, token: storeToken } };
}

type Reply = { status: number; body: { status?: string; error?: string } };
const CHECK_INBOX: Reply = { status: 202, body: { status: "check_inbox" } };

const HOUR_MS = 3_600_000;

/** The confirmation send's Resend idempotency key: one email per address per UTC hour. An HMAC of the address and the
 * hour, so the key names no address; nothing is stored on our side (Resend keeps a key 24 h). */
export function confirmKey(email: string, hour: number, secret: string): string {
  const mac = createHmac("sha256", secret).update(`newsletter-confirm:v1\n${email.toLowerCase()}\n${hour}`).digest("hex");
  return `newsletter-confirm/v1/${mac}`;
}

export async function signup(input: unknown, cfg: NewsletterConfig, mailer: Mailer, now = Date.now()): Promise<Reply> {
  if (!input || typeof input !== "object") return { status: 400, body: { error: "invalid" } };
  const b = input as Record<string, unknown>;
  // Honeypot: a field people never see. A bot that fills it is told "check your inbox" and nothing is sent.
  if (typeof b.website === "string" && b.website.trim() !== "") return CHECK_INBOX;
  if (b.consent !== true) return { status: 400, body: { error: "consent" } };
  if (!validEmail(b.email)) return { status: 400, body: { error: "email" } };
  const board = { id: String(b.board ?? ""), name: String(b.board_name ?? "") };
  if (!BOARD_ID.test(board.id) || !verifyBoard(board, String(b.board_sig ?? ""), cfg.secret)) {
    return { status: 400, body: { error: "board" } };
  }
  // One confirmation per address per UTC hour (2026-12-05): the token is signed at the hour's start, so a repeat within
  // the hour builds the same email byte for byte (its link lives 47-48 h), and the hour's key makes Resend send it once.
  const hour = Math.floor(now / HOUR_MS) * HOUR_MS;
  const token = signConfirmToken({ email: b.email, board: board.id }, cfg.secret, hour);
  const link = `${cfg.siteUrl}/api/newsletter/confirm?t=${encodeURIComponent(token)}`;
  const sent = await mailer.sendConfirmation(b.email, board.id, board.name, link, confirmKey(b.email, hour, cfg.secret));
  return sent ? CHECK_INBOX : { status: 503, body: { error: "unavailable" } };
}

/** The path the confirm route redirects to. */
export async function confirm(token: string, cfg: NewsletterConfig, subscribers: Subscribers): Promise<string> {
  const v = verifyConfirmToken(token, cfg.secret);
  if (!v.ok) return `/newsletter/confirmed?status=${v.reason}`;
  const ok = await subscribers.subscribe(v.email, v.board);
  return `/newsletter/confirmed?board=${encodeURIComponent(v.board)}&status=${ok ? "ok" : "error"}`;
}

/** The path the unsubscribe route redirects to (the one-click link in every digest email). */
export async function unsubscribe(token: string, cfg: NewsletterConfig, subscribers: Subscribers): Promise<string> {
  const v = verifyUnsubscribeToken(token, cfg.secret);
  if (!v.ok) return "/newsletter/confirmed?status=invalid";
  const ok = await subscribers.unsubscribe(v.id, v.board);
  return `/newsletter/confirmed?board=${encodeURIComponent(v.board)}&status=${ok ? "unsubscribed" : "unsubscribe_error"}`;
}
