// Server wiring for the newsletter (SPEC-monetization.md §4): the config from env, the Resend mailer (send-only) and the
// subscriber store built from it. Null when the owner has not set the env secrets or the store: then no form renders
// and the routes answer 503 (or land on the error page).
import { createResend } from "./resend.ts";
import { createStore } from "./store.ts";
import { newsletterConfig, type NewsletterConfig } from "./handlers.ts";
import { signBoard } from "./token.ts";

export function serverNewsletter(): {
  cfg: NewsletterConfig;
  mailer: ReturnType<typeof createResend>;
  subscribers: ReturnType<typeof createStore>;
} | null {
  const cfg = newsletterConfig(process.env);
  if (!cfg) return null;
  return {
    cfg,
    mailer: createResend({ apiKey: cfg.apiKey, from: cfg.from, replyTo: cfg.replyTo, base: cfg.base }),
    subscribers: createStore({ url: cfg.store.url, token: cfg.store.token, secret: cfg.secret }),
  };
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
