import type { Metadata } from "next";
import Link from "next/link";
import { NewsletterConfirmedTracker } from "@/components/NewsletterSignup";

// Where the double opt-in link and the unsubscribe button land (SPEC-monetization.md §4). Not for search engines.
export const metadata: Metadata = { title: "Newsletter", robots: { index: false, follow: false } };
export const dynamic = "force-dynamic";

const BOARD_ID = /^[a-z0-9][a-z0-9-]{0,80}$/;

const MESSAGES: Record<string, string> = {
  ok: "You are subscribed. We email you only in weeks when this board gets new firmware, at most once a week.",
  expired: "That link has expired (links last 48 hours). Sign up again from the board's page.",
  invalid: "That link is not valid. Sign up again from the board's page.",
  error: "We could not finish your subscription right now, and nothing was stored. Please try again later.",
  unsubscribed: "You are unsubscribed. You will get no more new-firmware emails for this board.",
  unsubscribe_error: "We could not unsubscribe you right now. Please use the link again later.",
};

export default async function NewsletterConfirmed({ searchParams }: PageProps<"/newsletter/confirmed">) {
  const params = await searchParams;
  const status = typeof params.status === "string" && params.status in MESSAGES ? params.status : "invalid";
  const board = typeof params.board === "string" && BOARD_ID.test(params.board) ? params.board : null;
  return (
    <main id="main" className="container newsletter-confirmed" tabIndex={-1}>
      <h1>{status === "ok" ? "Subscribed" : status === "unsubscribed" ? "Unsubscribed" : "Newsletter"}</h1>
      <p data-status={status}>{MESSAGES[status]}</p>
      {board && <p><Link href={`/parts/${board}`}>Back to the board</Link></p>}
      {status === "ok" && board && <NewsletterConfirmedTracker board={board} />}
    </main>
  );
}
