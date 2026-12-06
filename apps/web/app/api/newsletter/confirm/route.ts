// GET /api/newsletter/confirm?t=<signed token> — the double opt-in link (SPEC-monetization.md §4). Subscribes the
// address in our subscriber store, then redirects to /newsletter/confirmed with the outcome. Never logs the address.
import { withEspAtlasGuard } from "@/lib/browtux";
import { confirm } from "@/lib/newsletter/handlers";
import { serverNewsletter } from "@/lib/newsletter/server";

export const dynamic = "force-dynamic";

export const GET = withEspAtlasGuard(async (request: Request): Promise<Response> => {
  const url = new URL(request.url);
  const nl = serverNewsletter();
  const path = nl ? await confirm(url.searchParams.get("t") ?? "", nl.cfg, nl.subscribers) : "/newsletter/confirmed?status=error";
  return new Response(null, { status: 303, headers: { location: new URL(path, url.origin).toString(), "cache-control": "no-store" } });
});
