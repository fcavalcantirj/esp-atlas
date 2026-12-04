// Copies the recipes' first-seen dates (docs/telemetry/recipes-seen.json, written by Jr's tick through
// jr/recipes_seen.py) into lib/generated/ for the weekly newsletter cron (lib/newsletter/digest.ts,
// SPEC-monetization.md §7). No file upstream means no file here: the cron then answers 503 and sends nothing.
import { copyFileSync, existsSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const source = join(web, "..", "..", "docs", "telemetry", "recipes-seen.json");
const target = join(web, "lib", "generated", "recipes-seen.json");
mkdirSync(dirname(target), { recursive: true });
rmSync(target, { force: true });
if (existsSync(source)) {
  copyFileSync(source, target);
  console.log(`recipes-seen: copied ${source}`);
} else {
  console.log("recipes-seen: no docs/telemetry/recipes-seen.json; the newsletter digest will send nothing");
}
