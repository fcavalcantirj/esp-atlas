// Newsletter double opt-in (SPEC-monetization.md §4). Resend has no built-in double opt-in, so the signup route mails
// this signed link and only the confirm route, given a valid and unexpired signature, creates the contact. The token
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
 * boards and never puts caller-chosen text in an email. An unsigned id could make the confirm step create Resend Topics
 * until the Free plan's unpublished Topic limit is spent. */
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
