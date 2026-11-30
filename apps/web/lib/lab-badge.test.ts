import { test } from "node:test";
import assert from "node:assert/strict";
import { LAB_BADGE_TEXT, labBadge } from "./lab-badge.ts";

// The hardware lab's badge (docs/handovers/2026-11-30-jr-hardware-lab, S4): "REAL TESTED BY ATLAS JR", only on a
// recipe whose `tested` says the lab booted this exact version, and only when that fact carries its two cited sources.
const ASSET = "https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin";
const LOG = `https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/${"a".repeat(40)}/docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/r.log`;
const tested = {
  status: "boots", via: "lab", as_of: "2026-12-01", version: "1.9.0", asset_url: ASSET, sha256: "3".repeat(64),
  offset: "0x0", board_serial: "70:AF:09:DF:B4:FC", log_url: LOG, capture_seconds: 30, resets: 1,
};
const sources = [
  { field: "tested.asset_url", url: ASSET, verified: "2026-12-01" },
  { field: "tested.log_url", url: LOG, verified: "2026-12-01" },
];
const recipe = { board: "m5cardputer-adv", tested, sources };

test("the badge reads exactly REAL TESTED BY ATLAS JR and names version, board and date, linking the log", () => {
  const b = labBadge(recipe, "M5Stack Cardputer-Adv");
  assert.ok(b);
  assert.equal(b.text, "REAL TESTED BY ATLAS JR");
  assert.equal(LAB_BADGE_TEXT, "REAL TESTED BY ATLAS JR");
  assert.equal(b.detail, "v1.9.0 · M5Stack Cardputer-Adv · 2026-12-01");
  assert.equal(b.href, LOG);
  assert.match(b.label, /version 1\.9\.0 booted on M5Stack Cardputer-Adv on 2026-12-01/);
  assert.match(b.label, /boot log/);
});

test("no badge without a tested fact, or for a broken one", () => {
  assert.equal(labBadge({ board: "b", tested: null, sources }, "B"), null);
  assert.equal(labBadge({ board: "b", sources }, "B"), null);
  assert.equal(labBadge({ ...recipe, tested: { ...tested, status: "broken" } }, "B"), null);
  assert.equal(labBadge({ ...recipe, tested: { ...tested, via: "report" } }, "B"), null);
});

test("no badge without both cited sources whose url IS the fact's url", () => {
  assert.equal(labBadge({ ...recipe, sources: [] }, "B"), null);
  assert.equal(labBadge({ ...recipe, sources: [sources[0]] }, "B"), null);
  assert.equal(labBadge({ ...recipe, sources: [sources[1]] }, "B"), null);
  assert.equal(labBadge({ ...recipe, sources: [sources[0], { ...sources[1], url: "https://x" }] }, "B"), null);
});

test("no badge when the log is not an immutable raw url in this repository", () => {
  const bad = "https://example.com/log";
  assert.equal(labBadge({ ...recipe, tested: { ...tested, log_url: bad },
    sources: [sources[0], { ...sources[1], url: bad }] }, "B"), null);
});
