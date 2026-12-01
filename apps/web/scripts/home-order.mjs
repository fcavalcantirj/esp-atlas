// Copies the home's card order (docs/telemetry/home-order.json, written weekly by jr/home_order.py from the tick)
// into lib/generated/ for lib/home-order.ts. No file upstream means no file here: the home then keeps the API's
// star order. Never invents an order.
import { copyFileSync, existsSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const source = join(web, "..", "..", "docs", "telemetry", "home-order.json");
const target = join(web, "lib", "generated", "home-order.json");
mkdirSync(dirname(target), { recursive: true });
rmSync(target, { force: true });
if (existsSync(source)) {
  copyFileSync(source, target);
  console.log(`home-order: copied ${source}`);
} else {
  console.log("home-order: no docs/telemetry/home-order.json yet; the home keeps the API's star order");
}
