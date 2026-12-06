"use client";

import { useEffect, useRef, useState } from "react";
import { track } from "@/lib/analytics";
import { NEWSLETTER_ANCHOR, newsletterCtaParams, newsletterCtaText } from "@/lib/newsletter/cta";

// "New firmware for your board" (SPEC-monetization.md §4). The form posts to our own route (no third-party script or
// cookie); the address goes nowhere until its owner clicks the emailed confirmation link. A ticked consent box is
// required everywhere. It starts unticked and ticks itself only on the visitor's own action (the top CTA's click, typing
// in the email field; owner 2026-12-02); it stays visible, an untick sticks, and the emailed confirmation remains the
// real consent. Events carry the board as `part_id` and the page type as `surface` (registered/collected GA4
// dimensions; 47 of 50 slots are taken) and never the address. Strings are proposals for the owner.

export interface SignupBoard {
  id: string;
  name: string;
  sig: string;
}

type State = "idle" | "sending" | "check_inbox" | "error";

/** Ticks the consent box on the visitor's own action, unless they already set it by hand: an untick sticks. The mark
 *  sits on the box itself, so the form and the top CTA (separate components) read the same state. */
function tickConsent(box: HTMLInputElement | null) {
  if (box && !box.dataset.setByHand) box.checked = true;
}

export default function NewsletterSignup({ boards, surface }: { boards: SignupBoard[]; surface: "board" | "firmware" }) {
  const [boardId, setBoardId] = useState(boards.length === 1 ? boards[0].id : "");
  const [state, setState] = useState<State>("idle");
  const ref = useRef<HTMLFormElement>(null);
  const shown = useRef(false);
  const consent = useRef<HTMLInputElement>(null);
  const inFlight = useRef(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || boards.length === 0) return;
    const io = new IntersectionObserver((entries) => {
      if (!shown.current && entries.some((e) => e.isIntersecting)) {
        shown.current = true;
        track("newsletter_shown", { part_id: boards.length === 1 ? boards[0].id : undefined, surface });
        io.disconnect();
      }
    });
    io.observe(el);
    return () => io.disconnect();
  }, [boards, surface]);

  if (boards.length === 0) return null;
  const board = boards.find((b) => b.id === boardId);
  const single = boards.length === 1 ? boards[0] : null;

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!board) return;
    if (inFlight.current) return;
    inFlight.current = true;
    const data = new FormData(e.currentTarget);
    setState("sending");
    try {
      const grantResponse = await fetch("/api/form-grant", {
        method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ action: "newsletter_signup", board: board.id, board_name: board.name, board_sig: board.sig }),
      });
      if (grantResponse.status !== 201) { setState("error"); return; }
      const grantBody = await grantResponse.json() as { grant?: unknown };
      if (typeof grantBody.grant !== "string") { setState("error"); return; }
      const res = await fetch("/api/newsletter", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ email: data.get("email"), board: board.id, board_name: board.name, board_sig: board.sig,
          consent: data.get("consent") === "on", website: data.get("website") ?? "", grant: grantBody.grant }),
      });
      if (res.status === 202) {
        setState("check_inbox");
        track("newsletter_signup", { part_id: board.id, surface });
      } else {
        setState("error");
      }
    } catch {
      setState("error");
    } finally {
      inFlight.current = false;
    }
  }

  return (
    <section id={NEWSLETTER_ANCHOR} className="newsletter" aria-labelledby={`newsletter-${surface}`} tabIndex={-1}>
      <h2 id={`newsletter-${surface}`}>{single ? `New firmware for ${single.name}` : "New firmware for your board"}</h2>
      {state === "check_inbox" ? (
        <p className="newsletter-done" role="status">Check your inbox: we sent a link to confirm. Nothing is stored until you click it.</p>
      ) : (
        <form ref={ref} className="newsletter-form" onSubmit={submit}>
          <p className="newsletter-what">
            At most one email a week, only in weeks when {single ? "this board" : "your board"} gets new firmware. You confirm by
            email first, and every email has a one-click unsubscribe.
          </p>
          {!single && (
            <label className="newsletter-field">
              <span>Board</span>
              <select value={boardId} onChange={(e) => setBoardId(e.target.value)} required>
                <option value="">Choose your board</option>
                {boards.map((b) => (
                  <option key={b.id} value={b.id}>{b.name}</option>
                ))}
              </select>
            </label>
          )}
          <label className="newsletter-field">
            <span>Email</span>
            <input type="email" name="email" autoComplete="email" required maxLength={254}
              onInput={() => tickConsent(consent.current)} />
          </label>
          <label className="newsletter-consent">
            <input ref={consent} type="checkbox" name="consent" required onChange={(e) => { e.currentTarget.dataset.setByHand = "true"; }} />
            <span>Email me when new firmware for this board appears on esp-atlas.</span>
          </label>
          <input className="newsletter-hp" type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden="true" />
          <button type="submit" className="btn btn--primary btn--sm" disabled={state === "sending" || !board}>{state === "sending" ? "Sending…" : "Subscribe"}</button>
          {state === "error" && <p className="newsletter-error" role="alert">Could not subscribe right now. Please try again later.</p>}
        </form>
      )}
    </section>
  );
}

/** The one-line call to action near the top of the page (SPEC-monetization.md §4, owner 2026-12-01). A real anchor to
 *  the form, so it works without JS; with JS it scrolls there (instantly under reduced motion: the site's
 *  `scroll-behavior: smooth` would otherwise animate even an "auto" scroll), focuses the first field still to fill, ticks
 *  the form's consent box unless the visitor set it by hand (the visitor's own "Subscribe" click; owner 2026-12-02) and
 *  fires `newsletter_cta_click`. In the page flow, never fixed: it cannot cover content. */
export function NewsletterCta({ boards, surface }: { boards: SignupBoard[]; surface: "board" | "firmware" }) {
  const text = newsletterCtaText(boards);
  if (!text) return null;
  const textId = `newsletter-cta-${surface}`;

  function jump(e: React.MouseEvent<HTMLAnchorElement>) {
    const section = document.getElementById(NEWSLETTER_ANCHOR);
    if (!section) return;
    e.preventDefault();
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    section.scrollIntoView({ behavior: reduce ? "instant" : "smooth", block: "start" });
    const field =
      section.querySelector<HTMLElement>("select:invalid") ??
      section.querySelector<HTMLElement>("input[type=email]") ??
      section;
    field.focus({ preventScroll: true });
    tickConsent(section.querySelector<HTMLInputElement>("input[name=consent]"));
    track("newsletter_cta_click", newsletterCtaParams(boards, surface));
  }

  return (
    <p className="newsletter-cta">
      <span id={textId}>{text}</span>
      <a href={`#${NEWSLETTER_ANCHOR}`} className="btn btn--sm newsletter-cta-btn" aria-describedby={textId} onClick={jump}>
        Subscribe
      </a>
    </p>
  );
}

/** Fires newsletter_confirmed once on /newsletter/confirmed when the confirmation succeeded. */
export function NewsletterConfirmedTracker({ board }: { board: string }) {
  const sent = useRef(false);
  useEffect(() => {
    if (sent.current) return;
    sent.current = true;
    track("newsletter_confirmed", { part_id: board });
  }, [board]);
  return null;
}
