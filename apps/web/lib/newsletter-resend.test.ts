import { test } from "node:test";
import assert from "node:assert/strict";
import { createResend } from "./newsletter/resend.ts";
import { createFakeResend, FAKE_KEY } from "../tests/fixtures/newsletter-provider.mjs";

// SPEC-monetization.md §4 (owner 2026-12-01): the Resend key is send-only, so the adapter only sends: the confirmation
// email (POST /emails) and the weekly digest (POST /emails/batch). Subscribers live in our own store.
function setup() {
  const fake = createFakeResend();
  const resend = createResend({ apiKey: FAKE_KEY, base: "https://fake.resend", from: "esp-atlas <news@example.com>", fetch: fake.fetch });
  return { fake, resend };
}

const mail = (to: string) => ({ from: "esp-atlas <news@example.com>", to: [to], subject: "s", text: "t", html: "<p>t</p>",
  headers: { "List-Unsubscribe": "<https://esp-atlas.test/u>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click" } });

test("a wrong key is a refusal, never a silent success", async () => {
  const fake = createFakeResend();
  const resend = createResend({ apiKey: "re_wrong", base: "https://fake.resend", from: "x <x@example.com>", fetch: fake.fetch });
  assert.equal(await resend.sendConfirmation("a@example.com", "b1", "Board One", "https://esp-atlas.com/c?t=x", "k-confirm"), false);
  assert.equal(await resend.sendBatch([mail("a@example.com")], "k1"), "HTTP 401 missing_api_key");
  assert.equal(fake.state.emails.length, 0);
});

test("the confirmation email names the board, the cadence and the link, and goes to that address only", async () => {
  const { fake, resend } = setup();
  assert.equal(await resend.sendConfirmation("a@example.com", "m5stick-s3", "M5StickS3", "https://esp-atlas.com/api/newsletter/confirm?t=abc", "k-confirm"), true);
  const [m] = fake.state.emails;
  assert.deepEqual(m.to, ["a@example.com"]);
  assert.equal(m.from, "esp-atlas <news@example.com>");
  assert.match(m.subject, /M5StickS3/);
  assert.match(m.text, /https:\/\/esp-atlas\.com\/api\/newsletter\/confirm\?t=abc/);
  assert.match(m.text, /once a week/i);
  assert.match(m.html, /href="https:\/\/esp-atlas\.com\/api\/newsletter\/confirm\?t=abc"/);
});

test("a batch goes in one call with its idempotency key and each email's own headers; a repeat of the key sends nothing", async () => {
  const { fake, resend } = setup();
  assert.equal(await resend.sendBatch([mail("a@example.com"), mail("b@example.com")], "digest-k"), true);
  assert.equal(await resend.sendBatch([mail("a@example.com"), mail("b@example.com")], "digest-k"), true);
  assert.deepEqual(fake.state.batches, [{ key: "digest-k", size: 2 }]);
  assert.deepEqual(fake.state.emails.map((m: { to: string[] }) => m.to[0]), ["a@example.com", "b@example.com"]);
  assert.equal(fake.state.emails[0].headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click");
});
