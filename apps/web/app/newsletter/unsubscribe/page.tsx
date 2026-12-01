import type { Metadata } from "next";

// Where a digest email's "Unsubscribe" link lands (SPEC-monetization.md §4). One button that POSTs the signed token to
// /api/newsletter/unsubscribe: opening the link alone changes nothing, so a mail scanner that follows links never
// unsubscribes anyone. Not for search engines.
export const metadata: Metadata = { title: "Unsubscribe", robots: { index: false, follow: false } };
export const dynamic = "force-dynamic";

const TOKEN = /^[A-Za-z0-9_-]{1,400}\.[A-Za-z0-9_-]{1,100}$/;

export default async function NewsletterUnsubscribe({ searchParams }: PageProps<"/newsletter/unsubscribe">) {
  const params = await searchParams;
  const token = typeof params.t === "string" && TOKEN.test(params.t) ? params.t : null;
  return (
    <main id="main" className="container newsletter-confirmed" tabIndex={-1}>
      <h1>Unsubscribe</h1>
      {token ? (
        <form method="post" action={`/api/newsletter/unsubscribe?t=${encodeURIComponent(token)}`}>
          <p>Stop the new-firmware emails for this board?</p>
          <button type="submit" className="btn">Unsubscribe</button>
        </form>
      ) : (
        <p data-status="invalid">That link is not valid.</p>
      )}
    </main>
  );
}
