import { NextResponse, type NextRequest } from "next/server";
import { inspectEspAtlasRequest } from "./lib/browtux";

export async function proxy(request: NextRequest) {
  const { response } = await inspectEspAtlasRequest(request, process.env, "proxy");
  if (response) return response;
  return NextResponse.next();
}

export const config = {
  // Exclude only exact reserved static assets plus exact lowercase /api/ (guarded in-region in iad1
  // by Next.js Route Handlers and api/index.py ASGI middleware). Preserve lookalikes (/api, /API/*,
  // /faviconXico, /_next/staticish).
  matcher: [
    "/((?!api/|_next/static(?:/|$)|_next/image(?:/|$)|favicon\\.ico$|icon\\.svg$|og-default\\.png$|board-images/cardputer\\.avif$).*)",
  ],
};
