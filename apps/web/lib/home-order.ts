import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Example, FirmwareExample } from "./api.ts";

// The home's first screen (site-360 leftovers S2b, owner rule 2026-11-30): 12 firmware cards, 8 by search demand
// and 4 by GitHub stars, interleaved. jr/home_order.py writes docs/telemetry/home-order.json weekly from the tick;
// the build copies it to lib/generated/home-order.json (package.json vercel-build). Missing or malformed means the
// API's own order (stars), never a guess.
export const HOME_CARDS = 12;
export const HOME_ORDER_FILE = "lib/generated/home-order.json";

export type HomeSlot = { id: string; source: "search" | "stars"; value: number };
export type HomeOrder = { generated: string; slots: HomeSlot[] };
export type HomeCard = { example: FirmwareExample; source: HomeSlot["source"] | null };

export function parseHomeOrder(value: unknown): HomeOrder | null {
  if (!value || typeof value !== "object") return null;
  const { generated, slots } = value as { generated?: unknown; slots?: unknown };
  if (typeof generated !== "string" || !Array.isArray(slots)) return null;
  const out: HomeSlot[] = [];
  for (const slot of slots) {
    const { id, source, value: n } = (slot ?? {}) as Record<string, unknown>;
    if (typeof id !== "string" || (source !== "search" && source !== "stars") || typeof n !== "number") return null;
    out.push({ id, source, value: n });
  }
  return { generated, slots: out };
}

export function readHomeOrder(path = join(process.cwd(), HOME_ORDER_FILE)): HomeOrder | null {
  try {
    return parseHomeOrder(JSON.parse(readFileSync(path, "utf8")));
  } catch {
    return null;
  }
}

/** The home's cards: the order file's firmware first (skipping ids the API no longer lists), then the API's order. */
export function orderHomeFirmware(examples: Example[], order: HomeOrder | null, n = HOME_CARDS): HomeCard[] {
  const firmware = examples.filter((e): e is FirmwareExample => e.kind === "firmware");
  const byId = new Map(firmware.map((e) => [e.firmware, e]));
  const cards: HomeCard[] = [];
  const placed = new Set<string>();
  for (const slot of order?.slots ?? []) {
    const example = byId.get(slot.id);
    if (!example || placed.has(slot.id)) continue;
    cards.push({ example, source: slot.source });
    placed.add(slot.id);
  }
  for (const example of firmware) {
    if (placed.has(example.firmware)) continue;
    cards.push({ example, source: null });
    placed.add(example.firmware);
  }
  return cards.slice(0, n);
}
