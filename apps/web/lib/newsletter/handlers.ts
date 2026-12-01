// Newsletter signup and confirmation (SPEC-monetization.md §4), as pure functions the two Next routes wrap
// (app/api/newsletter/route.ts, app/api/newsletter/confirm/route.ts). Signup stores nothing: it mails a signed link.
// Confirm subscribes. The address is never logged; errors name a reason, never the input.
import type { SubscribeResult } from "./resend.ts";
import { BOARD_ID, signConfirmToken, validEmail, verifyBoard, verifyConfirmToken } from "./token.ts";

export interface NewsletterConfig {
  apiKey: string;
  secret: string;
  from: string;
  siteUrl: string;
  replyTo?: string;
  base?: string;
}

export interface NewsletterProvider {
  subscribe(email: string, board: string): Promise<SubscribeResult>;
  sendConfirmation(email: string, board: string, boardName: string, link: string): Promise<boolean>;
}

/** The feature's server config, or null (feature off: no form renders) unless the owner set the Resend key, a signing
 * secret of 16+ characters and a sender. On Vercel it runs in Production only (VERCEL_ENV), so a preview never sends.
 * RESEND_API_BASE exists for the test suite's fake provider. */
export function newsletterConfig(env: Record<string, string | undefined>): NewsletterConfig | null {
  if (env.VERCEL_ENV && env.VERCEL_ENV !== "production") return null;
  const apiKey = env.RESEND_API_KEY?.trim();
  const secret = env.NEWSLETTER_SIGNING_SECRET?.trim();
  const from = env.NEWSLETTER_FROM?.trim();
  if (!apiKey || !secret || secret.length < 16 || !from || !from.includes("@")) return null;
  const siteUrl = (env.NEWSLETTER_SITE_URL || env.NEXT_PUBLIC_SITE_URL || "https://esp-atlas.com").replace(/\/+$/, "");
  const replyTo = validEmail(env.NEWSLETTER_REPLY_TO?.trim()) ? env.NEWSLETTER_REPLY_TO!.trim() : undefined;
  return { apiKey, secret, from, siteUrl, replyTo, base: env.RESEND_API_BASE?.trim() || undefined };
}

type Reply = { status: number; body: { status?: string; error?: string } };
const CHECK_INBOX: Reply = { status: 202, body: { status: "check_inbox" } };

export async function signup(input: unknown, cfg: NewsletterConfig, provider: NewsletterProvider): Promise<Reply> {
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
  const token = signConfirmToken({ email: b.email, board: board.id }, cfg.secret);
  const link = `${cfg.siteUrl}/api/newsletter/confirm?t=${encodeURIComponent(token)}`;
  const sent = await provider.sendConfirmation(b.email, board.id, board.name, link);
  return sent ? CHECK_INBOX : { status: 503, body: { error: "unavailable" } };
}

/** The path the confirm route redirects to. */
export async function confirm(token: string, cfg: NewsletterConfig, provider: NewsletterProvider): Promise<string> {
  const v = verifyConfirmToken(token, cfg.secret);
  if (!v.ok) return `/newsletter/confirmed?status=${v.reason}`;
  const result = await provider.subscribe(v.email, v.board);
  return `/newsletter/confirmed?board=${encodeURIComponent(v.board)}&status=${result.ok ? "ok" : "error"}`;
}
