// /api/newsletter/unsubscribe?t=<signed token> — the one-click unsubscribe (SPEC-monetization.md §4; RFC 8058). A mail
// client's List-Unsubscribe-Post and the button on /newsletter/unsubscribe both POST here; the POST removes that board
// from the subscriber and redirects to /newsletter/confirmed with the outcome. A GET (a link scanner, a client without
// RFC 8058) changes nothing: it goes to the one-button page. Never logs the address (the token carries only an id).
import { withEspAtlasGuard } from "@/lib/browtux";
import { unsubscribe } from "@/lib/newsletter/handlers";
import { serverNewsletter } from "@/lib/newsletter/server";

export const dynamic = "force-dynamic";

function redirect(path: string, origin: string): Response {
  return new Response(null, { status: 303, headers: { location: new URL(path, origin).toString(), "cache-control": "no-store" } });
}

export const POST = withEspAtlasGuard(async (request: Request): Promise<Response> => {
  const url = new URL(request.url);
  const nl = serverNewsletter();
  const path = nl ? await unsubscribe(url.searchParams.get("t") ?? "", nl.cfg, nl.subscribers) : "/newsletter/confirmed?status=unsubscribe_error";
  return redirect(path, url.origin);
});

export const GET = withEspAtlasGuard(async (request: Request): Promise<Response> => {
  const url = new URL(request.url);
  return redirect(`/newsletter/unsubscribe?t=${encodeURIComponent(url.searchParams.get("t") ?? "")}`, url.origin);
});
