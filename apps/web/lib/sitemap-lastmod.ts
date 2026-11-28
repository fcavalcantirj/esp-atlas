import { readFileSync } from "node:fs";
import { join } from "node:path";

// The sitemap's <lastmod> values, read at request time from the file scripts/data-lastmod.mjs writes during the
// build (git committer dates, never a clock). Anything missing or malformed means "no date": the sitemap then
// omits <lastmod> rather than inventing one.
export type DataLastmod = { parts: Record<string, string>; firmware: Record<string, string> };

export const DATA_LASTMOD_FILE = "lib/generated/data-lastmod.json";
const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$/;

function dateMap(value: unknown): Record<string, string> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const out: Record<string, string> = {};
  for (const [id, date] of Object.entries(value)) {
    if (typeof date !== "string" || !ISO.test(date) || Number.isNaN(Date.parse(date))) return null;
    out[id] = date;
  }
  return out;
}

export function parseDataLastmod(value: unknown): DataLastmod | null {
  if (!value || typeof value !== "object") return null;
  const { parts, firmware } = value as { parts?: unknown; firmware?: unknown };
  const p = dateMap(parts);
  const f = dateMap(firmware);
  return p && f ? { parts: p, firmware: f } : null;
}

export function readDataLastmod(path = join(process.cwd(), DATA_LASTMOD_FILE)): DataLastmod | null {
  try {
    return parseDataLastmod(JSON.parse(readFileSync(path, "utf8")));
  } catch {
    return null;
  }
}

/** The latest of some committer dates, or undefined when none is known. */
export function latestDate(dates: Array<string | undefined>): string | undefined {
  let best: string | undefined;
  for (const date of dates) if (date && (!best || Date.parse(date) > Date.parse(best))) best = date;
  return best;
}

/** `{ lastModified }` when the date is known, else nothing (the sitemap entry then has no <lastmod>). */
export function lastModifiedEntry(date: string | undefined): { lastModified?: string } {
  return date ? { lastModified: date } : {};
}
