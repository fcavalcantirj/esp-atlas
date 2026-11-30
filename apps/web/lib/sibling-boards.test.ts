import { test } from "node:test";
import assert from "node:assert/strict";
import { NO_CLAIM, SIBLING_HEADING, SIBLING_NOTE, siblingBoards } from "./sibling-boards.ts";

// site-360 leftovers S4 (owner-delegated 2026-11-29): a board with no firmware recipe lists other boards on the same
// chip that have some, as navigation only. The copy says they are OTHER boards; it never says firmware runs here.
const part = (id: string, soc_ref: string | null, type = "board", name = id) => ({ id, name, type, soc_ref });
const recipes = (board: string, n: number) => Array.from({ length: n }, (_, i) => ({ board, firmware: `f${i}` }));

test("same-chip boards with recipes, most recipes first, at most six, never the board itself", () => {
  const parts = [part("lonely", "esp32-s3"), part("a", "esp32-s3"), part("b", "esp32-s3"), part("c", "esp32-s3"),
    part("d", "esp32-s3"), part("e", "esp32-s3"), part("f", "esp32-s3"), part("g", "esp32-s3"),
    part("other-chip", "esp32-c3"), part("no-recipes", "esp32-s3"), part("esp32-s3", null, "soc"),
    part("module", "esp32-s3", "module")];
  const rs = [...recipes("a", 2), ...recipes("b", 9), ...recipes("c", 5), ...recipes("d", 1), ...recipes("e", 3),
    ...recipes("f", 7), ...recipes("g", 4), ...recipes("other-chip", 20), ...recipes("module", 8), ...recipes("lonely", 0)];
  assert.deepEqual(siblingBoards({ id: "lonely", soc_ref: "esp32-s3" }, parts, rs).map((s) => [s.id, s.recipes]),
    [["b", 9], ["f", 7], ["c", 5], ["g", 4], ["e", 3], ["a", 2]]);
});

test("ties go by name, and a board without a chip or without siblings gets none", () => {
  const parts = [part("x", "esp32"), part("zeta", "esp32", "board", "Zeta"), part("alpha", "esp32", "board", "Alpha")];
  const rs = [...recipes("zeta", 2), ...recipes("alpha", 2)];
  assert.deepEqual(siblingBoards({ id: "x", soc_ref: "esp32" }, parts, rs).map((s) => s.id), ["alpha", "zeta"]);
  assert.deepEqual(siblingBoards({ id: "x", soc_ref: null }, parts, rs), []);
  assert.deepEqual(siblingBoards({ id: "x", soc_ref: "esp32-h2" }, parts, rs), []);
});

test("the copy names other boards and never claims compatibility", () => {
  assert.equal(SIBLING_HEADING, "Boards with the same chip that have firmware");
  assert.equal(SIBLING_NOTE, "Firmware listed there is for those boards, not verified on this one.");
  for (const text of [SIBLING_HEADING, SIBLING_NOTE]) assert.doesNotMatch(text, NO_CLAIM);
  for (const claim of ["compatible boards", "Runs on this chip", "works with your board"]) assert.match(claim, NO_CLAIM);
});
