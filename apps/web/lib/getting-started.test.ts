import { test } from "node:test";
import assert from "node:assert/strict";
import { citedGettingStarted } from "./getting-started.ts";

// site-360 leftovers S3 (2026-11-29): Jr fills and cites `getting_started` on most boards (110 of 122 with the source
// row) but no page rendered it. Cite-or-omit: the link renders only when the record cites the field.
const URL = "https://docs.m5stack.com/en/core/basic";

test("a cited getting_started is the link", () => {
  assert.equal(citedGettingStarted({ frontmatter: { getting_started: URL },
    sources: [{ field: "getting_started", url: URL, verified: "2026-11-28" }] }), URL);
});

test("present but uncited renders nothing (cite-or-omit)", () => {
  assert.equal(citedGettingStarted({ frontmatter: { getting_started: URL },
    sources: [{ field: "*", url: URL, verified: "2026-09-21" }] }), null);
  assert.equal(citedGettingStarted({ frontmatter: { getting_started: URL } }), null);
});

test("absent, empty or not a web address renders nothing", () => {
  const cited = [{ field: "getting_started", url: URL, verified: "2026-11-28" }];
  for (const value of [undefined, "", "   ", "javascript:alert(1)", "ftp://x", 42]) {
    assert.equal(citedGettingStarted({ frontmatter: { getting_started: value }, sources: cited }), null, String(value));
  }
  assert.equal(citedGettingStarted({ sources: cited }), null);
});
