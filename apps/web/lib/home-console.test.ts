import { test } from "node:test";
import assert from "node:assert/strict";
import type { Recipe, Status } from "./api.ts";
import { boardFirmwareCounts, defaultPair, parseNewest, railFirmware, topBoards } from "./home-console.ts";

// The home's flash console (IA-r1, 2026-12-03): the pre-filled pair, the in-browser mark, the board row and the live
// line all come from the catalog's own records, never from an editorial pick.
function recipe(board: string, firmware: string, status: string, flash: Recipe["flash"] = null): Recipe {
  return { id: `${board}__${firmware}`, type: "recipe", board, firmware, status, chip_family: "esp32-s3",
    firmware_version: null, flash, verified_by: null, verified_at: null, notes: null, sources: [] };
}
const BIN = { method: "release-bin", manifest_url: null, bin_url: "https://example.com/a.bin", offset: "0x0", env: null, partition: null };
const WEB = { method: "esp-web-tools", manifest_url: "https://example.com/m.json", bin_url: null, offset: null, env: null, partition: null };
const HANDOFF = { method: "web-flasher", manifest_url: null, bin_url: null, offset: null, env: null, partition: null };

test("a board's firmware count is its distinct firmware, broken and build-target recipes excluded", () => {
  const counts = boardFirmwareCounts([
    recipe("cardputer", "bruce", "known-good"), recipe("cardputer", "launcher", "unverified"),
    recipe("cardputer", "ghost", "broken"), recipe("cardputer", "plan", "build-target"), recipe("t-deck", "bruce", "declared"),
  ]);
  assert.equal(counts.get("cardputer"), 2);
  assert.equal(counts.get("t-deck"), 1);
});

test("the pre-filled pair is the first ordered firmware with a known-good recipe, on its most-served board", () => {
  const recipes = [
    recipe("cardputer-adv", "flipper-adv", "unverified"),                        // first in order, but no known-good
    recipe("stick-s3", "bruce", "known-good"), recipe("cardputer", "bruce", "known-good"),
    recipe("t-deck", "bruce", "unverified"), recipe("cardputer", "launcher", "known-good"),
  ];
  const counts = boardFirmwareCounts(recipes);
  assert.deepEqual(defaultPair(["flipper-adv", "bruce", "launcher"], recipes, counts), { firmware: "bruce", board: "cardputer" });
  assert.equal(defaultPair(["flipper-adv"], recipes, counts), null);
});

test("a tie between boards falls back to the board id, so the pick is stable", () => {
  const recipes = [recipe("b-board", "fw", "known-good"), recipe("a-board", "fw", "known-good")];
  assert.deepEqual(defaultPair(["fw"], recipes, boardFirmwareCounts(recipes)), { firmware: "fw", board: "a-board" });
});

test("the in-browser mark goes only to firmware with a real rail (lib/flash-rail), never a handoff or a broken recipe", () => {
  const rails = railFirmware([
    recipe("cardputer", "bruce", "known-good", BIN), recipe("t-deck", "nerdminer", "unverified", WEB),
    recipe("cardputer", "marauder", "known-good", HANDOFF), recipe("core2", "ghost", "broken", BIN),
  ]);
  assert.deepEqual([...rails].sort(), ["bruce", "nerdminer"]);
});

test("the board row is ordered by firmware count, then id, and capped", () => {
  const counts = new Map([["core2", 21], ["cardputer", 75], ["t-deck", 22], ["stickc-plus2", 22]]);
  assert.deepEqual(topBoards(counts, 3), ["cardputer", "stickc-plus2", "t-deck"]);
});

test("the live line's newest entry is read from the status report, and omitted when it is not there", () => {
  const status = (detail: string): Status => ({ status: "operational", generated_at: "2026-12-04T00:00:00Z",
    components: [{ name: "Jr / catalog", status: "ok", detail }] } as unknown as Status);
  assert.deepEqual(parseNewest(status("newest: tonexonecontroller (verified 2026-12-02)")), { id: "tonexonecontroller", verified: "2026-12-02" });
  assert.equal(parseNewest(status("something else")), null);
  assert.equal(parseNewest(null), null);
});
