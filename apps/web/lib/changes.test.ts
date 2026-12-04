import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { classify, generate, latestGauge, parseNameStatus, recordFields, summarize, windowStart } from "../scripts/changes-this-week.mjs";
import { parseChanges, readChanges, weekCounts } from "./changes.ts";

// "Changed this week": what main added, updated and removed in the 7 days before HEAD, from git only (never a clock),
// shown on the home's live line and /status (ALIVE, docs/DARK-FACTORY.md). Unknown = omitted.

test("classify names the three record kinds by their directory and ignores everything else", () => {
  assert.deepEqual(classify("data/boards/m5stack/m5cardputer/board.md"), { kind: "boards", id: "m5cardputer" });
  assert.deepEqual(classify("data/firmware/bruce/firmware.md"), { kind: "firmware", id: "bruce" });
  assert.deepEqual(classify("data/recipes/m5cardputer__bruce/recipe.md"), { kind: "recipes", id: "m5cardputer__bruce" });
  for (const p of ["data/firmware/bruce/readme.pt.md", "data/firmware/bruce/signals.json", "docs/x.md", "data/boards/m5stack/x/notes.md"]) {
    assert.equal(classify(p), null, p);
  }
});

test("windowStart is seven days before HEAD's own date, whatever its offset", () => {
  assert.equal(windowStart("2026-12-04T10:00:00-03:00"), "2026-11-27T13:00:00.000Z");
  assert.throws(() => windowStart("yesterday"));
});

test("parseNameStatus reads sha, date and each A/M/D path, newest commit first", () => {
  const log = "\0abc\x012026-12-03T10:00:00Z\n\nA\tdata/firmware/x/firmware.md\nM\tdata/boards/b/y/board.md\n"
    + "\0def\x012026-12-01T10:00:00Z\n\nD\tdata/recipes/y__x/recipe.md\n";
  assert.deepEqual(parseNameStatus(log), [
    { sha: "abc", date: "2026-12-03T10:00:00Z", status: "A", path: "data/firmware/x/firmware.md" },
    { sha: "abc", date: "2026-12-03T10:00:00Z", status: "M", path: "data/boards/b/y/board.md" },
    { sha: "def", date: "2026-12-01T10:00:00Z", status: "D", path: "data/recipes/y__x/recipe.md" },
  ]);
  assert.throws(() => parseNameStatus("\0nodate\n\nA\tdata/x.md\n"));
});

test("summarize: added wins over later edits, a removal counts, added-and-removed is nothing, readmes are ignored", () => {
  const e = (status: string, path: string, i: number) => ({ sha: `s${i}`, date: "2026-12-0" + (9 - i) + "T00:00:00Z", status, path });
  const sum = summarize([
    e("M", "data/firmware/x/firmware.md", 1), e("A", "data/firmware/x/firmware.md", 2),     // added, then edited
    e("M", "data/boards/b/y/board.md", 1),                                                 // only edited
    e("D", "data/recipes/y__z/recipe.md", 1),                                              // removed
    e("D", "data/recipes/q__w/recipe.md", 1), e("A", "data/recipes/q__w/recipe.md", 2),   // came and went
    e("A", "data/firmware/x/readme.pt.md", 1),                                             // not a record
  ]);
  assert.deepEqual(sum.added.firmware.map((r) => r.id), ["x"]);
  assert.deepEqual(sum.modified.firmware, []);
  assert.deepEqual(sum.modified.boards.map((r) => r.id), ["y"]);
  assert.deepEqual(sum.removed, { boards: 0, firmware: 0, recipes: 1 });
  assert.deepEqual(sum.added.recipes, []);
});

test("recordFields and latestGauge read only what the site shows", () => {
  assert.deepEqual(recordFields("---\nid: m5cardputer\nname: \"Cardputer\"\nnotes:\n  name: nested\n---\nname: body\n"), { id: "m5cardputer", name: "Cardputer" });
  assert.deepEqual(recordFields("no frontmatter"), {});
  assert.equal(recordFields('---\nname: "LORA Tunnel \\u2014 Cardputer ADV \\"Cap\\""\n---\n').name, 'LORA Tunnel — Cardputer ADV "Cap"');
  assert.equal(recordFields("---\nname: 'O''Brien'\n---\n").name, "O'Brien");
  const g = latestGauge('{"date":"2026-12-03","finite_overall_pct":78.3}\n{"date":"2026-12-04","finite_overall_pct":78.4,"boards_pct":62.6,"boards_zero_firmware":59,"top_gap":"modules.psram"}\n');
  assert.deepEqual(g, { date: "2026-12-04", finite_overall_pct: 78.4, boards_pct: 62.6, boards_zero_firmware: 59, top_gap: "modules.psram" });
  assert.equal(latestGauge("not json"), null);
  assert.equal(latestGauge(""), null);
});

test("parseChanges accepts the build's shape and refuses anything else", () => {
  const ok = { head: "h", as_of: "2026-12-04T10:00:00Z", since: "2026-11-27T10:00:00Z", window_days: 7,
    added: { boards: [{ id: "b", name: "B" }], firmware: [], recipes: [] }, modified: { boards: [], firmware: [], recipes: [] },
    removed: { boards: 0, firmware: 1, recipes: 0 }, gauge: null };
  const c = parseChanges(ok);
  assert.ok(c);
  assert.deepEqual(weekCounts(c), { added: 1, updated: 0 });
  assert.equal(c.removed.firmware, 1);
  assert.equal(parseChanges({ ...ok, added: { boards: [{ id: "" }] } }), null);
  assert.equal(parseChanges({ ...ok, as_of: "soon" }), null);
  assert.equal(parseChanges("x"), null);
  assert.equal(readChanges("/nonexistent/changes.json"), null);
});

function run(cwd: string, args: string[], env: Record<string, string> = {}) {
  return execFileSync("git", args, { cwd, encoding: "utf8", env: { ...process.env, ...env } });
}

test("generate reads the week from a real repository's first-parent history, never from a clock", () => {
  const repo = mkdtempSync(join(tmpdir(), "changes-"));
  const output = join(repo, "out", "changes.json");
  const write = (rel: string, text: string) => { mkdirSync(dirname(join(repo, rel)), { recursive: true }); writeFileSync(join(repo, rel), text); };
  const commit = (date: string, msg: string) => run(repo, ["commit", "-q", "-am", msg],
    { GIT_AUTHOR_DATE: date, GIT_COMMITTER_DATE: date, GIT_AUTHOR_NAME: "t", GIT_AUTHOR_EMAIL: "t@x", GIT_COMMITTER_NAME: "t", GIT_COMMITTER_EMAIL: "t@x" });
  try {
    run(repo, ["init", "-q", "-b", "main"]);
    write("data/boards/m5stack/m5cardputer/board.md", "---\nid: m5cardputer\nname: Cardputer\n---\n");
    write("data/firmware/old/firmware.md", "---\nid: old\nname: Old\n---\n");
    run(repo, ["add", "-A"]); commit("2026-11-10T10:00:00Z", "old");
    write("data/boards/m5stack/m5cardputer/board.md", "---\nid: m5cardputer\nname: Cardputer\nflash_mb: 8\n---\n");
    write("data/firmware/bruce/firmware.md", "---\nid: bruce\nname: Bruce\n---\n");
    write("data/recipes/m5cardputer__bruce/recipe.md", "---\nid: m5cardputer__bruce\n---\n");
    write("docs/telemetry/data-trend.jsonl", '{"date":"2026-12-01","finite_overall_pct":78.3,"boards_zero_firmware":59}\n');
    run(repo, ["add", "-A"]); commit("2026-12-01T10:00:00-03:00", "this week");
    const r = generate({ cwd: repo, env: {}, output });
    assert.equal(r.written, true);
    const doc = readChanges(output)!;
    assert.equal(doc.as_of, "2026-12-01T10:00:00-03:00");
    assert.equal(doc.since, "2026-11-24T13:00:00.000Z");
    assert.deepEqual(doc.added.firmware, [{ id: "bruce", name: "Bruce" }]);
    assert.deepEqual(doc.added.recipes, [{ id: "m5cardputer__bruce", name: "m5cardputer × bruce" }]);
    assert.deepEqual(doc.modified.boards, [{ id: "m5cardputer", name: "Cardputer" }]);
    assert.deepEqual(doc.added.boards, []);                                   // added three weeks earlier
    assert.deepEqual(doc.gauge, { date: "2026-12-01", finite_overall_pct: 78.3, boards_pct: null, boards_zero_firmware: 59, top_gap: null });
    assert.deepEqual(weekCounts(doc), { added: 2, updated: 1 });
  } finally {
    rmSync(repo, { recursive: true, force: true });
  }
});

test("generate removes the output and says why when there is no git history to read", () => {
  const dir = mkdtempSync(join(tmpdir(), "nogit-"));
  const output = join(dir, "changes.json");
  writeFileSync(output, "stale");
  try {
    const r = generate({ cwd: dir, env: {}, output });
    assert.equal(r.written, false);
    assert.throws(() => readFileSync(output));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
