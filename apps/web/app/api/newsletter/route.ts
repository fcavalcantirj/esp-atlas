// POST /api/newsletter — newsletter signup (SPEC-monetization.md §4). Mails a signed confirmation link; stores nothing.
// Never logs the address. 503 when the owner has not configured the newsletter.
import { signup } from "@/lib/newsletter/handlers";
import { serverNewsletter } from "@/lib/newsletter/server";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<Response> {
  const nl = serverNewsletter();
  if (!nl) return Response.json({ error: "unavailable" }, { status: 503 });
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json({ error: "invalid" }, { status: 400 });
  }
  const reply = await signup(body, nl.cfg, nl.provider);
  return Response.json(reply.body, { status: reply.status, headers: { "cache-control": "private, no-store" } });
}
