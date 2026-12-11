import { NextResponse, type NextRequest } from "next/server";
import { inspectEspAtlasRequest, isStateChangingRequest } from "./lib/browtux";

export async function proxy(request: NextRequest) {
  // Page views and reads never call the decision service (2026-12-11, see lib/browtux.ts "Scope").
  if (!isStateChangingRequest(request.method, new URL(request.url).pathname)) return NextResponse.next();
  const { response } = await inspectEspAtlasRequest(request, process.env, "proxy");
  if (response) return response;
  return NextResponse.next();
}

export const config = {
  // Exclude only exact reserved static assets plus exact lowercase /api/* routes guarded
  // in-region in iad1 by Next.js Route Handlers and api/index.py ASGI middleware. Keep
  // /api/newsletter* (SPEC-monetization.md §5) and lookalikes (/api, /API/*, /faviconXico,
  // /_next/staticish) guarded by proxy.ts.
  matcher: [
    "/((?!api/(?!newsletter(?:/|$))|_next/static(?:/|$)|_next/image(?:/|$)|favicon\\.ico$|icon\\.svg$|og-default\\.png$|board-images/cardputer\\.avif$).*)",
  ],
};
