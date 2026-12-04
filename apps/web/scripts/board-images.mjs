// Writes lib/generated/board-images.json: each board record's own cited picture (the `images:` block of
// data/boards/<brand>/<id>/board.md, the same fields components/part/BoardImage.tsx shows), so /boards can draw a
// picture per tile without one API call per board. A record without an `images:` block gets no entry: the tile then
// shows no picture, never a guessed one.
import { mkdirSync, readFileSync, readdirSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const root = join(web, "..", "..", "data", "boards");
const target = join(web, "lib", "generated", "board-images.json");

/** The frontmatter's `id:` and the `photo:` / `pinout:` URLs of its top-level `images:` block. */
export function readImages(text) {
  const fm = /^---\n([\s\S]*?)\n---/.exec(text)?.[1];
  if (!fm) return null;
  const id = /^id:\s*['"]?([^'"\s]+)['"]?\s*$/m.exec(fm)?.[1];
  const block = /^images:\n((?:[ \t]+\S.*\n?)+)/m.exec(fm)?.[1] ?? "";
  const url = (key) => new RegExp(`^[ \\t]+${key}:\\s*['"]?(https?://[^'"\\s]+)['"]?\\s*$`, "m").exec(block)?.[1] ?? null;
  const photo = url("photo");
  const pinout = url("pinout");
  return id ? { id, photo, pinout } : null;
}

const out = {};
if (existsSync(root)) {
  for (const brand of readdirSync(root)) {
    const brandDir = join(root, brand);
    let entries = [];
    try { entries = readdirSync(brandDir); } catch { continue; }
    for (const dir of entries) {
      const file = join(brandDir, dir, "board.md");
      if (!existsSync(file)) continue;
      const rec = readImages(readFileSync(file, "utf8"));
      if (rec && (rec.photo || rec.pinout)) out[rec.id] = { photo: rec.photo, pinout: rec.pinout };
    }
  }
}
mkdirSync(dirname(target), { recursive: true });
writeFileSync(target, `${JSON.stringify(out, null, 0)}\n`);
console.log(`board-images: ${Object.keys(out).length} boards with a cited picture`);
