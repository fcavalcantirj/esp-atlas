import { readFileSync } from "node:fs";
import { join } from "node:path";

// "Changed this week" (scripts/changes-this-week.mjs writes lib/generated/changes.json at build from git history):
// read at render by the home's live line and /status's factory block. A missing or malformed file is null, and the
// pages show nothing for the week, never a guess (ALIVE, docs/DARK-FACTORY.md).
export const CHANGES_FILE = "lib/generated/changes.json";

export type ChangeRecord = { id: string; name: string };
export type ChangeSet = { boards: ChangeRecord[]; firmware: ChangeRecord[]; recipes: ChangeRecord[] };
export type Gauge = {
  date: string;
  finite_overall_pct: number;
  boards_pct: number | null;
  boards_zero_firmware: number | null;
  top_gap: string | null;
};
export type Changes = {
  head: string;
  as_of: string;
  since: string;
  window_days: number;
  added: ChangeSet;
  modified: ChangeSet;
  removed: Record<keyof ChangeSet, number>;
  gauge: Gauge | null;
};

const KINDS = ["boards", "firmware", "recipes"] as const;

function records(value: unknown): ChangeRecord[] | null {
  if (!Array.isArray(value)) return null;
  const out: ChangeRecord[] = [];
  for (const r of value) {
    const { id, name } = (r ?? {}) as Record<string, unknown>;
    if (typeof id !== "string" || !id || typeof name !== "string" || !name) return null;
    out.push({ id, name });
  }
  return out;
}

function changeSet(value: unknown): ChangeSet | null {
  if (!value || typeof value !== "object") return null;
  const v = value as Record<string, unknown>;
  const boards = records(v.boards);
  const firmware = records(v.firmware);
  const recipes = records(v.recipes);
  return boards && firmware && recipes ? { boards, firmware, recipes } : null;
}

export function parseChanges(value: unknown): Changes | null {
  if (!value || typeof value !== "object") return null;
  const v = value as Record<string, unknown>;
  if (typeof v.head !== "string" || typeof v.as_of !== "string" || typeof v.since !== "string") return null;
  if (typeof v.window_days !== "number" || Number.isNaN(Date.parse(v.as_of))) return null;
  const added = changeSet(v.added);
  const modified = changeSet(v.modified);
  if (!added || !modified) return null;
  const rm = (v.removed ?? {}) as Record<string, unknown>;
  const removed = { boards: 0, firmware: 0, recipes: 0 };
  for (const k of KINDS) removed[k] = typeof rm[k] === "number" ? (rm[k] as number) : 0;
  let gauge: Gauge | null = null;
  const g = v.gauge as Record<string, unknown> | null | undefined;
  if (g && typeof g === "object" && typeof g.date === "string" && typeof g.finite_overall_pct === "number") {
    const num = (x: unknown) => (typeof x === "number" ? x : null);
    gauge = { date: g.date, finite_overall_pct: g.finite_overall_pct, boards_pct: num(g.boards_pct),
      boards_zero_firmware: num(g.boards_zero_firmware), top_gap: typeof g.top_gap === "string" ? g.top_gap : null };
  }
  return { head: v.head, as_of: v.as_of, since: v.since, window_days: v.window_days, added, modified, removed, gauge };
}

export function readChanges(path = join(process.cwd(), CHANGES_FILE)): Changes | null {
  try {
    return parseChanges(JSON.parse(readFileSync(path, "utf8")));
  } catch {
    return null;
  }
}

/** The two numbers the home's live line shows. */
export function weekCounts(c: Changes): { added: number; updated: number } {
  const n = (s: ChangeSet) => s.boards.length + s.firmware.length + s.recipes.length;
  return { added: n(c.added), updated: n(c.modified) };
}
