// Server wiring for the newsletter (SPEC-monetization.md §4): the config from env and the Resend adapter built from it.
// Null when the owner has not set the env secrets: then no form renders and both routes answer 503.
import { createResend } from "./resend";
import { newsletterConfig, type NewsletterConfig } from "./handlers";
import { signBoard } from "./token";

export function serverNewsletter(): { cfg: NewsletterConfig; provider: ReturnType<typeof createResend> } | null {
  const cfg = newsletterConfig(process.env);
  if (!cfg) return null;
  return { cfg, provider: createResend({ apiKey: cfg.apiKey, from: cfg.from, replyTo: cfg.replyTo, base: cfg.base }) };
}

export interface SignupBoard {
  id: string;
  name: string;
  sig: string;
}

/** The boards a signup form may offer, each signed at render; [] when the newsletter is off. */
export function signupBoards(boards: { id: string; name: string }[]): SignupBoard[] {
  const cfg = newsletterConfig(process.env);
  if (!cfg) return [];
  return boards.map((b) => ({ id: b.id, name: b.name, sig: signBoard(b, cfg.secret) }));
}
