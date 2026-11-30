// Same-chip siblings for a board with no firmware recipe (site-360 leftovers S4, owner-delegated 2026-11-29):
// navigation only. Other boards built on the same SoC that do have recipes, each linking to its own page. The copy
// says they are OTHER boards; nothing here claims firmware runs on this one (cite-or-omit: no recipe, no claim).

export const SIBLING_HEADING = "Boards with the same chip that have firmware";
export const SIBLING_NOTE = "Firmware listed there is for those boards, not verified on this one.";
/** Phrases a sibling list may never use: they would read as a compatibility claim about THIS board. */
export const NO_CLAIM = /compatible|runs on|works with/i;
export const SIBLING_MAX = 6;

export interface Sibling {
  id: string;
  name: string;
  recipes: number;
}

export function siblingBoards(
  board: { id: string; soc_ref?: string | null },
  parts: ReadonlyArray<{ id: string; name: string; type: string; soc_ref?: string | null }>,
  recipes: ReadonlyArray<{ board: string }>,
  max = SIBLING_MAX,
): Sibling[] {
  if (!board.soc_ref) return [];
  const counts = new Map<string, number>();
  for (const r of recipes) counts.set(r.board, (counts.get(r.board) ?? 0) + 1);
  return parts
    .filter((p) => p.type === "board" && p.id !== board.id && p.soc_ref === board.soc_ref && (counts.get(p.id) ?? 0) > 0)
    .map((p) => ({ id: p.id, name: p.name, recipes: counts.get(p.id) ?? 0 }))
    .sort((a, b) => b.recipes - a.recipes || a.name.localeCompare(b.name) || a.id.localeCompare(b.id))
    .slice(0, max);
}
