import type { SourceEntry } from "./api";

/** The board's official getting-started guide, or null (site-360 leftovers S3, 2026-11-29). Cite-or-omit: only an
 * http(s) `getting_started` that the record cites with a `sources[]` row for that field; anything else renders nothing. */
export function citedGettingStarted(part: { frontmatter?: Record<string, unknown>; sources?: SourceEntry[] }): string | null {
  const value = part.frontmatter?.getting_started;
  if (typeof value !== "string" || !/^https?:\/\/\S+$/.test(value.trim())) return null;
  return (part.sources ?? []).some((s) => s.field === "getting_started") ? value.trim() : null;
}
