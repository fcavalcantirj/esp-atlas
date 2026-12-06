import { NextResponse, type NextRequest } from "next/server";
import { inspectEspAtlasRequest } from "./lib/browtux";

export async function proxy(request: NextRequest) {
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
