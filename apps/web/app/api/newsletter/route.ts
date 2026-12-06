// POST /api/newsletter — newsletter signup (SPEC-monetization.md §4). Mails a signed confirmation link; stores nothing.
// Never logs the address. 503 when the owner has not configured the newsletter.
import { withEspAtlasGuard } from "../../../lib/browtux.ts";
import { signup } from "../../../lib/newsletter/handlers.ts";
import { serverNewsletter } from "../../../lib/newsletter/server.ts";
import { createEspAtlasFormGrants, grantFailureResponse, NEWSLETTER_GRANT_ACTION, newsletterGrantContext } from "../../../lib/newsletter/form-grants.ts";
import { BOARD_ID, validEmail, verifyBoard } from "../../../lib/newsletter/token.ts";

export const dynamic = "force-dynamic";

export const POST = withEspAtlasGuard(async (request: Request): Promise<Response> => {
  const nl = serverNewsletter();
  if (!nl) return Response.json({ error: "unavailable" }, { status: 503 });
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json({ error: "invalid" }, { status: 400 });
  }
  if (!body || typeof body !== "object") return Response.json({ error: "invalid" }, { status: 400 });
  const b = body as Record<string, unknown>;
  // Preserve the honeypot contract: it performs no external work and intentionally looks successful.
  if (typeof b.website === "string" && b.website.trim() !== "") {
    const reply = await signup(body, nl.cfg, nl.mailer);
    return Response.json(reply.body, { status: reply.status, headers: { "cache-control": "private, no-store" } });
  }
  const board = { id: String(b.board ?? ""), name: String(b.board_name ?? ""), sig: String(b.board_sig ?? "") };
  if (b.consent !== true || !validEmail(b.email) || !BOARD_ID.test(board.id) || !verifyBoard(board, board.sig, nl.cfg.secret)) {
    const reply = await signup(body, nl.cfg, nl.mailer);
    return Response.json(reply.body, { status: reply.status, headers: { "cache-control": "private, no-store" } });
  }
  const grants = createEspAtlasFormGrants();
  if (!grants || typeof b.grant !== "string") return Response.json({ error: "grant_unavailable" }, { status: 503 });
  const accepted = await grants.consume(request, b.grant, { action: NEWSLETTER_GRANT_ACTION, method: "POST", context: newsletterGrantContext(board) });
  if (accepted.status !== "accepted") return grantFailureResponse(accepted);
  const reply = await signup(body, nl.cfg, nl.mailer);
  return Response.json(reply.body, { status: reply.status, headers: { "cache-control": "private, no-store" } });
});
