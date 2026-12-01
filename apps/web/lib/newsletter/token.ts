// Newsletter double opt-in (SPEC-monetization.md §4). Resend has no built-in double opt-in, so the signup route mails
// this signed link and only the confirm route, given a valid and unexpired signature, stores the subscriber. The token
// travels only in the email sent to that address; nothing is stored before confirmation. Server-only.
import { createHmac, timingSafeEqual } from "node:crypto";

export const TOKEN_TTL_MS = 48 * 3600_000;
const EMAIL = /^[^\s@<>"']{1,64}@[^\s@<>"']{1,190}\.[A-Za-z]{2,24}$/;
export const BOARD_ID = /^[a-z0-9][a-z0-9-]{0,80}$/;

export function validEmail(value: unknown): value is string {
  return typeof value === "string" && value.length <= 254 && EMAIL.test(value);
}

function mac(payload: string, secret: string): string {
  return createHmac("sha256", secret).update(payload).digest("base64url");
}

export function signConfirmToken(sub: { email: string; board: string }, secret: string, now = Date.now()): string {
  if (!secret || secret.length < 16) throw new Error("newsletter signing secret missing or shorter than 16 characters");
  if (!validEmail(sub.email)) throw new Error("invalid email");
  if (!BOARD_ID.test(sub.board)) throw new Error("invalid board id");
  const payload = Buffer.from(JSON.stringify({ e: sub.email, b: sub.board, x: now + TOKEN_TTL_MS })).toString("base64url");
  return `${payload}.${mac(payload, secret)}`;
}

export type VerifyResult = { ok: true; email: string; board: string } | { ok: false; reason: "invalid" | "expired" };

export function verifyConfirmToken(token: string, secret: string, now = Date.now()): VerifyResult {
  const parts = (token ?? "").split(".");
  if (parts.length !== 2 || !parts[0] || !parts[1] || !secret) return { ok: false, reason: "invalid" };
  const [payload, sig] = parts;
  const want = Buffer.from(mac(payload, secret));
  const got = Buffer.from(sig);
  if (want.length !== got.length || !timingSafeEqual(want, got)) return { ok: false, reason: "invalid" };
  let data: { e?: unknown; b?: unknown; x?: unknown };
  try {
    data = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
  } catch {
    return { ok: false, reason: "invalid" };
  }
  if (!validEmail(data.e) || typeof data.b !== "string" || !BOARD_ID.test(data.b) || typeof data.x !== "number") {
    return { ok: false, reason: "invalid" };
  }
  if (now > data.x) return { ok: false, reason: "expired" };
  return { ok: true, email: data.e, board: data.b };
}

/** A board the server rendered a signup form for (id and display name), signed so the signup route accepts only real
 * boards and never puts caller-chosen text in an email or in a store key. */
export function signBoard(board: { id: string; name: string }, secret: string): string {
  if (!BOARD_ID.test(board.id)) throw new Error("invalid board id");
  return createHmac("sha256", secret).update(`board:${board.id}\n${board.name}`).digest("base64url");
}

export function verifyBoard(board: { id: string; name: string }, sig: string, secret: string): boolean {
  if (!board || !BOARD_ID.test(board.id ?? "") || typeof board.name !== "string" || typeof sig !== "string" || !secret) return false;
  const want = Buffer.from(signBoard(board, secret));
  const got = Buffer.from(sig);
  return want.length === got.length && timingSafeEqual(want, got);
}

/** The one-click unsubscribe link (SPEC-monetization.md §4, owner 2026-12-01: the Resend key is send-only, so the
 *  unsubscribe is ours). It names the subscriber by its store id (lib/newsletter/store.ts subscriberId), never the
 *  address, and never expires: an old email's link still works. Signed under its own label, so a confirm token is never
 *  an unsubscribe token or the reverse. */
const SUBSCRIBER_ID = /^[0-9a-f]{64}$/;

function unsubscribeMac(payload: string, secret: string): string {
  return createHmac("sha256", secret).update(`unsubscribe:${payload}`).digest("base64url");
}

export function signUnsubscribeToken(sub: { id: string; board: string }, secret: string): string {
  if (!secret || secret.length < 16) throw new Error("newsletter signing secret missing or shorter than 16 characters");
  if (!SUBSCRIBER_ID.test(sub.id)) throw new Error("invalid subscriber id");
  if (!BOARD_ID.test(sub.board)) throw new Error("invalid board id");
  const payload = Buffer.from(JSON.stringify({ i: sub.id, b: sub.board })).toString("base64url");
  return `${payload}.${unsubscribeMac(payload, secret)}`;
}

export function verifyUnsubscribeToken(token: string, secret: string): { ok: true; id: string; board: string } | { ok: false } {
  const parts = (token ?? "").split(".");
  if (parts.length !== 2 || !parts[0] || !parts[1] || !secret) return { ok: false };
  const want = Buffer.from(unsubscribeMac(parts[0], secret));
  const got = Buffer.from(parts[1]);
  if (want.length !== got.length || !timingSafeEqual(want, got)) return { ok: false };
  try {
    const data = JSON.parse(Buffer.from(parts[0], "base64url").toString("utf8")) as { i?: unknown; b?: unknown };
    if (typeof data.i === "string" && SUBSCRIBER_ID.test(data.i) && typeof data.b === "string" && BOARD_ID.test(data.b)) {
      return { ok: true, id: data.i, board: data.b };
    }
  } catch {
    // fall through
  }
  return { ok: false };
}
