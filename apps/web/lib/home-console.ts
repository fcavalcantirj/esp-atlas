import type { Recipe, Status } from "./api.ts";
import { inBrowserRail } from "./flash-rail.ts";

// The home's flash console, firmware roll and board row (IA-r1, owner-approved "Bold" Flash Console, 2026-12-03).
// Pure functions over the catalog's own records: nothing here is an editorial pick, and anything the records do not
// carry is omitted rather than filled in.

/** Recipes that count as "runs on": a broken recipe installs nothing, a build-target is a claim about build files only. */
function counts(recipe: Recipe): boolean {
  return recipe.status !== "broken" && recipe.status !== "build-target";
}

/** Distinct firmware per board. */
export function boardFirmwareCounts(recipes: Recipe[]): Map<string, number> {
  const sets = new Map<string, Set<string>>();
  for (const r of recipes) {
    if (!counts(r)) continue;
    if (!sets.has(r.board)) sets.set(r.board, new Set());
    sets.get(r.board)!.add(r.firmware);
  }
  return new Map([...sets].map(([board, set]) => [board, set.size]));
}

/** Board ids ordered by firmware count (desc), then id (asc), capped at `n`. */
export function topBoards(firmwareCounts: Map<string, number>, n: number): string[] {
  return [...firmwareCounts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, n).map(([id]) => id);
}

/** The console's pre-filled pair: the first firmware in `order` with a known-good recipe, on that recipe's board with
 * the most firmware (ties by board id). Null when no ordered firmware has a known-good recipe. */
export function defaultPair(order: string[], recipes: Recipe[], firmwareCounts: Map<string, number>): { firmware: string; board: string } | null {
  for (const firmware of order) {
    const boards = recipes.filter((r) => r.firmware === firmware && r.status === "known-good").map((r) => r.board);
    if (boards.length === 0) continue;
    boards.sort((a, b) => (firmwareCounts.get(b) ?? 0) - (firmwareCounts.get(a) ?? 0) || a.localeCompare(b));
    return { firmware, board: boards[0] };
  }
  return null;
}

/** Firmware with at least one recipe the browser itself can flash (lib/flash-rail's rule; a handoff is not a rail). */
export function railFirmware(recipes: Recipe[]): Set<string> {
  return new Set(recipes.filter((r) => inBrowserRail(r, "closed")).map((r) => r.firmware));
}

/** Recipes for one firmware in the order the board picker shows them: known-good first, then by board firmware count. */
export function boardChoices(recipes: Recipe[], firmwareCounts: Map<string, number>): Recipe[] {
  const tier = (s: string) => ["known-good", "declared", "reported", "unverified"].indexOf(s) + 1 || 9;
  return recipes.filter(counts).sort((a, b) => tier(a.status) - tier(b.status)
    || (firmwareCounts.get(b.board) ?? 0) - (firmwareCounts.get(a.board) ?? 0) || a.board.localeCompare(b.board));
}

/** "newest: <id> (verified YYYY-MM-DD)" from the status report's catalog component; null when absent or reworded. */
export function parseNewest(status: Status | null | undefined): { id: string; verified: string } | null {
  for (const c of status?.components ?? []) {
    const m = /^newest: ([a-z0-9][a-z0-9-]*) \(verified (\d{4}-\d{2}-\d{2})\)$/.exec(c.detail ?? "");
    if (m) return { id: m[1], verified: m[2] };
  }
  return null;
}
