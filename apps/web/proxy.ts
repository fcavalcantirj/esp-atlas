import { NextResponse, type NextRequest } from "next/server";
import { inspectEspAtlasRequest } from "./lib/browtux";

export async function proxy(request: NextRequest) {
  const { response } = await inspectEspAtlasRequest(request);
  if (response) return response;
  return NextResponse.next();
}

export const config = {
  // Exclude only exact reserved static assets; preserve lookalikes (e.g. /faviconXico, /_next/staticish).
  matcher: [
    "/((?!_next/static(?:/|$)|_next/image(?:/|$)|favicon\\.ico$|icon\\.svg$|og-default\\.png$|board-images/cardputer\\.avif$).*)",
  ],
};
