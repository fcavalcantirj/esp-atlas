import { withEspAtlasGuard } from "../../../lib/browtux.ts";
import { createEspAtlasFormGrants, grantFailureResponse, NEWSLETTER_GRANT_ACTION, newsletterGrantContext } from "../../../lib/newsletter/form-grants.ts";
import { serverNewsletter } from "../../../lib/newsletter/server.ts";
import { BOARD_ID, verifyBoard } from "../../../lib/newsletter/token.ts";

export const dynamic = "force-dynamic";

function sameSiteSignal(request: Request, siteUrl: string): boolean {
  const allowed = new URL(siteUrl).origin;
  for (const name of ["origin", "referer"] as const) {
    const value = request.headers.get(name); if (!value) continue;
    try { if (new URL(value).origin !== allowed) return false; } catch { return false; }
  }
  return true;
}

export const POST = withEspAtlasGuard(async (request: Request): Promise<Response> => {
  const nl = serverNewsletter(); const grants = createEspAtlasFormGrants();
  if (!nl || !grants) return Response.json({ error: "unavailable" }, { status: 503 });
  if (!sameSiteSignal(request, nl.cfg.siteUrl)) return Response.json({ error: "origin" }, { status: 403 });
  let body: unknown; try { body = await request.json(); } catch { return Response.json({ error: "invalid" }, { status: 400 }); }
  if (!body || typeof body !== "object") return Response.json({ error: "invalid" }, { status: 400 });
  const b = body as Record<string, unknown>;
  const board = { id: String(b.board ?? ""), name: String(b.board_name ?? ""), sig: String(b.board_sig ?? "") };
  if (b.action !== NEWSLETTER_GRANT_ACTION || !BOARD_ID.test(board.id) || !verifyBoard(board, board.sig, nl.cfg.secret)) {
    return Response.json({ error: "invalid" }, { status: 400 });
  }
  const result = await grants.issue(request, { action: NEWSLETTER_GRANT_ACTION, method: "POST", context: newsletterGrantContext(board) });
  if (result.status !== "issued" || !result.token || !result.expiresAt) return grantFailureResponse(result);
  return Response.json({ grant: result.token, expires_at: result.expiresAt }, { status: 201, headers: { "cache-control": "private, no-store" } });
});
