import { strict as assert } from "node:assert";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import type { FirmwareExample } from "./api.ts";
import { HOME_CARDS, orderHomeFirmware, parseHomeOrder, readHomeOrder } from "./home-order.ts";

// site-360 leftovers S2b: the home's 12 cards follow docs/telemetry/home-order.json (8 by search demand, 4 by stars,
// written weekly by jr/home_order.py); without a readable file they keep the API's star order.
const ex = (id: string): FirmwareExample => ({ id: `run-${id}`, label: `Run ${id}`, kind: "firmware", group: "run-firmware", firmware: id, count: 1 });
const api = Array.from({ length: 20 }, (_, i) => ex(`fw${i}`));
const ORDER = {
  version: 1, generated: "2026-11-30", stars_from: "runtime",
  slots: [{ id: "fw9", source: "search", value: 1337 }, { id: "gone", source: "search", value: 900 },
    { id: "fw3", source: "stars", value: 5000 }, { id: "fw9", source: "search", value: 1 }],
};

test("the order file leads, unknown or repeated ids are skipped, the API's order fills the rest to twelve", () => {
  const cards = orderHomeFirmware(api, parseHomeOrder(ORDER));
  assert.equal(cards.length, HOME_CARDS);
  assert.deepEqual(cards.slice(0, 3).map((c) => [c.example.firmware, c.source]),
    [["fw9", "search"], ["fw3", "stars"], ["fw0", null]]);
  assert.equal(new Set(cards.map((c) => c.example.firmware)).size, HOME_CARDS);
});

test("no order file, or a malformed one, keeps the API's star order", () => {
  assert.deepEqual(orderHomeFirmware(api, null).map((c) => c.example.firmware), api.slice(0, 12).map((e) => e.firmware));
  assert.equal(parseHomeOrder({ slots: [{ id: 3 }] }), null);
  assert.equal(parseHomeOrder("nope"), null);
  assert.equal(readHomeOrder("/nonexistent/home-order.json"), null);
  const dir = mkdtempSync(join(tmpdir(), "home-order-"));
  writeFileSync(join(dir, "o.json"), JSON.stringify(ORDER));
  assert.equal(readHomeOrder(join(dir, "o.json"))?.slots.length, 4);
});

test("needs-examples never become home cards", () => {
  const mixed = [...api.slice(0, 2), { id: "n", label: "Battery", kind: "needs" as const, group: "just-show-me" as const, count: 3, needs: {} }];
  assert.deepEqual(orderHomeFirmware(mixed, null).map((c) => c.example.firmware), ["fw0", "fw1"]);
});
