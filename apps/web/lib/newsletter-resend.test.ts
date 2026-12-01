import { test } from "node:test";
import assert from "node:assert/strict";
import { createResend, TOPIC_PREFIX } from "./newsletter/resend.ts";
import { createFakeResend, FAKE_KEY } from "../tests/fixtures/newsletter-provider.mjs";

// SPEC-monetization.md §4: one segment for every subscriber, one Topic per board, and a refused Topic subscribes nobody.
function setup(opts = {}) {
  const fake = createFakeResend(opts);
  const resend = createResend({ apiKey: FAKE_KEY, base: "https://fake.resend", from: "esp-atlas <news@example.com>", fetch: fake.fetch });
  return { fake, resend };
}

test("a confirmed signup creates one contact in the newsletter segment, opted in to its board's topic", async () => {
  const { fake, resend } = setup();
  assert.deepEqual(await resend.subscribe("a@example.com", "m5stick-s3"), { ok: true });
  const [seg] = fake.state.segments;
  const [topic] = fake.state.topics;
  assert.equal(topic.name, `${TOPIC_PREFIX}m5stick-s3`);
  assert.equal(topic.default_subscription, "opt_out");
  assert.deepEqual(fake.state.contacts.map((c: { email: string; segments: string[]; topics: unknown[]; unsubscribed: boolean }) =>
    [c.email, c.segments, c.topics, c.unsubscribed]),
    [["a@example.com", [seg.id], [{ id: topic.id, subscription: "opt_in" }], false]]);
});

test("segments and topics are found again across pages, never duplicated", async () => {
  const { fake, resend } = setup();
  for (const board of ["b1", "b2", "b3", "b4", "b5"]) await resend.subscribe(`${board}@example.com`, board);
  assert.deepEqual(await resend.subscribe("z@example.com", "b5"), { ok: true });   // b5 sits on page 3 of the fake
  assert.equal(fake.state.segments.length, 1);
  assert.equal(fake.state.topics.length, 5);
});

test("an existing contact is re-subscribed to the new board without a duplicate", async () => {
  const { fake, resend } = setup();
  await resend.subscribe("a@example.com", "b1");
  fake.state.contacts[0].unsubscribed = true;
  assert.deepEqual(await resend.subscribe("a@example.com", "b2"), { ok: true });
  assert.equal(fake.state.contacts.length, 1);
  const c = fake.state.contacts[0];
  assert.equal(c.unsubscribed, false);
  assert.deepEqual(c.topics.map((t: { subscription: string }) => t.subscription), ["opt_in", "opt_in"]);
});

test("a refused topic subscribes nobody (fail closed)", async () => {
  const { fake, resend } = setup();
  assert.deepEqual(await resend.subscribe("a@example.com", "fixture-board-lonely"), { ok: false, reason: "topic_refused" });
  assert.equal(fake.state.contacts.length, 0);
});

test("a wrong key is a provider error, never a silent success", async () => {
  const fake = createFakeResend();
  const resend = createResend({ apiKey: "re_wrong", base: "https://fake.resend", from: "x <x@example.com>", fetch: fake.fetch });
  assert.deepEqual(await resend.subscribe("a@example.com", "b1"), { ok: false, reason: "provider_error" });
  assert.equal(await resend.sendConfirmation("a@example.com", "b1", "Board One", "https://esp-atlas.com/c?t=x"), false);
});

test("the confirmation email names the board, the cadence and the link, and goes to that address only", async () => {
  const { fake, resend } = setup();
  assert.equal(await resend.sendConfirmation("a@example.com", "m5stick-s3", "M5StickS3", "https://esp-atlas.com/api/newsletter/confirm?t=abc"), true);
  const [mail] = fake.state.emails;
  assert.deepEqual(mail.to, ["a@example.com"]);
  assert.equal(mail.from, "esp-atlas <news@example.com>");
  assert.match(mail.subject, /M5StickS3/);
  assert.match(mail.text, /https:\/\/esp-atlas\.com\/api\/newsletter\/confirm\?t=abc/);
  assert.match(mail.text, /once a week/i);
  assert.match(mail.html, /href="https:\/\/esp-atlas\.com\/api\/newsletter\/confirm\?t=abc"/);
});
