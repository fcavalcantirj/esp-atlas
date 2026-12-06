import { readFileSync } from "node:fs";
import { join } from "node:path";
import { withEspAtlasGuard } from "@/lib/browtux";
import { fetchAllPartsResult, fetchAllRecipes, fetchFirmwareList } from "@/lib/api-server";
import { handleDigest, parseSeen, type DigestCatalog } from "@/lib/newsletter/digest";

// The weekly newsletter digest (SPEC-monetization.md §7), called by the Vercel Cron in vercel.json (Mondays 12:00 UTC,
// catch-up 18:00 UTC) with `Authorization: Bearer <CRON_SECRET>`. Production only. `?dry_run=1` returns the plan and
// sends nothing. This route only wires the inputs: the recipes' first-seen dates the build copied
// (scripts/recipes-seen.mjs, traced into the function by next.config.ts) and the catalog the site serves.
export const dynamic = "force-dynamic";
export const maxDuration = 300;

const SEEN_FILE = "lib/generated/recipes-seen.json";

function loadSeen(): Record<string, string> | null {
  try {
    return parseSeen(JSON.parse(readFileSync(join(process.cwd(), SEEN_FILE), "utf8")));
  } catch {
    return null;
  }
}

async function loadCatalog(): Promise<DigestCatalog | null> {
  const [recipes, parts, firmware] = await Promise.all([fetchAllRecipes(), fetchAllPartsResult(), fetchFirmwareList()]);
  if (recipes.status !== "ok" || parts.status !== "ok" || firmware.status !== "ok") return null;
  return {
    recipes: recipes.data.results.map((r) => ({ id: r.id, board: r.board, firmware: r.firmware, status: String(r.status) })),
    boards: parts.data.results.filter((p) => p.type === "board").map((p) => ({ id: p.id, name: p.name })),
    firmware: firmware.data.results.map((f) => ({ id: f.id, name: f.name })),
  };
}

export const GET = withEspAtlasGuard(async (request: Request) => {
  const reply = await handleDigest({
    env: process.env,
    authorization: request.headers.get("authorization"),
    dryRun: new URL(request.url).searchParams.get("dry_run") === "1",
    now: new Date(),
    loadSeen,
    loadCatalog,
  });
  return Response.json(reply.body, { status: reply.status, headers: { "cache-control": "no-store" } });
});
