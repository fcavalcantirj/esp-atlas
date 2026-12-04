import { readFileSync } from "node:fs";
import { join } from "node:path";

// Each board's own cited picture (scripts/board-images.mjs reads the records' `images:` blocks at build). Missing or
// malformed file means no pictures, never guessed ones.
export const BOARD_IMAGES_FILE = "lib/generated/board-images.json";
export type BoardImages = Record<string, { photo: string | null; pinout: string | null }>;

export function parseBoardImages(value: unknown): BoardImages {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const out: BoardImages = {};
  const url = (v: unknown) => (typeof v === "string" && /^https?:\/\//.test(v) ? v : null);
  for (const [id, entry] of Object.entries(value as Record<string, unknown>)) {
    const { photo, pinout } = (entry ?? {}) as Record<string, unknown>;
    if (url(photo) || url(pinout)) out[id] = { photo: url(photo), pinout: url(pinout) };
  }
  return out;
}

export function readBoardImages(path = join(process.cwd(), BOARD_IMAGES_FILE)): BoardImages {
  try {
    return parseBoardImages(JSON.parse(readFileSync(path, "utf8")));
  } catch {
    return {};
  }
}
