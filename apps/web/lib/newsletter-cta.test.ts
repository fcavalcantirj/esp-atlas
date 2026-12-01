import { test } from "node:test";
import assert from "node:assert/strict";
import { NEWSLETTER_ANCHOR, newsletterCtaParams, newsletterCtaText } from "./newsletter/cta.ts";

// SPEC-monetization.md §4 "Top call to action": one line near the top of the page, a real anchor to the form, and an
// event that names the board only when the page has exactly one. Strings are proposals for the owner.

test("one board: the line names it and the event carries it", () => {
  const boards = [{ id: "m5stick-s3", name: "M5StickS3" }];
  assert.equal(newsletterCtaText(boards), "Get new firmware for M5StickS3 by email");
  assert.deepEqual(newsletterCtaParams(boards, "board"), { part_id: "m5stick-s3", surface: "board" });
});

test("several boards (a firmware page): the line says 'your board' and the event names none", () => {
  const boards = [{ id: "a", name: "A" }, { id: "b", name: "B" }];
  assert.equal(newsletterCtaText(boards), "Get new firmware for your board by email");
  assert.deepEqual(newsletterCtaParams(boards, "firmware"), { part_id: undefined, surface: "firmware" });
});

test("no board (the newsletter is off): no line", () => {
  assert.equal(newsletterCtaText([]), null);
});

test("the anchor is the form section's id", () => {
  assert.equal(NEWSLETTER_ANCHOR, "newsletter");
});
