import { test } from "node:test";
import assert from "node:assert/strict";
import { confirm, newsletterConfig, signup } from "./newsletter/handlers.ts";
import { createResend } from "./newsletter/resend.ts";
import { signBoard } from "./newsletter/token.ts";
import { createFakeResend, FAKE_KEY } from "../tests/fixtures/newsletter-provider.mjs";

// SPEC-monetization.md §4: the signup route sends only a confirmation email (nothing stored); the confirm route
// subscribes; every refusal is explicit, nothing about the address is logged.
const ENV = { RESEND_API_KEY: FAKE_KEY, NEWSLETTER_SIGNING_SECRET: "test-secret-0123456789abcdef",
  NEWSLETTER_FROM: "esp-atlas <news@example.com>", NEWSLETTER_SITE_URL: "https://esp-atlas.test" };
const BOARD = { id: "m5stick-s3", name: "M5StickS3" };

function setup() {
  const cfg = newsletterConfig(ENV)!;
  const fake = createFakeResend();
  const resend = createResend({ apiKey: cfg.apiKey, from: cfg.from, base: "https://fake.resend", fetch: fake.fetch });
  const body = (over: Record<string, unknown> = {}) => ({ email: "a@example.com", board: BOARD.id, board_name: BOARD.name,
    board_sig: signBoard(BOARD, cfg.secret), consent: true, website: "", ...over });
  return { cfg, fake, resend, body };
}

test("the feature is off unless the key, a 16+ character secret and a sender are all set", () => {
  assert.ok(newsletterConfig(ENV));
  for (const missing of ["RESEND_API_KEY", "NEWSLETTER_SIGNING_SECRET", "NEWSLETTER_FROM"]) {
    assert.equal(newsletterConfig({ ...ENV, [missing]: "" }), null, missing);
  }
  assert.equal(newsletterConfig({ ...ENV, NEWSLETTER_SIGNING_SECRET: "short" }), null);
});

test("a valid signup mails one confirmation link and stores nothing", async () => {
  const { cfg, fake, resend, body } = setup();
  assert.deepEqual(await signup(body(), cfg, resend), { status: 202, body: { status: "check_inbox" } });
  assert.equal(fake.state.emails.length, 1);
  assert.equal(fake.state.contacts.length, 0);
  assert.match(fake.state.emails[0].text, /https:\/\/esp-atlas\.test\/api\/newsletter\/confirm\?t=[\w-]+\.[\w-]+/);
});

test("signup refuses: no consent, a bad email, an unsigned or altered board", async () => {
  const { cfg, fake, resend, body } = setup();
  assert.equal((await signup(body({ consent: false }), cfg, resend)).status, 400);
  assert.equal((await signup(body({ email: "nope" }), cfg, resend)).status, 400);
  assert.equal((await signup(body({ board: "xiao-esp32s3" }), cfg, resend)).status, 400);
  assert.equal((await signup(body({ board_name: "Buy cheap pills" }), cfg, resend)).status, 400);
  assert.equal((await signup("not an object", cfg, resend)).status, 400);
  assert.equal(fake.state.emails.length, 0);
});

test("a filled honeypot looks like success and sends nothing", async () => {
  const { cfg, fake, resend, body } = setup();
  assert.deepEqual(await signup(body({ website: "http://spam" }), cfg, resend), { status: 202, body: { status: "check_inbox" } });
  assert.equal(fake.state.emails.length, 0);
});

test("the emailed link subscribes on confirm and lands on the confirmed page", async () => {
  const { cfg, fake, resend, body } = setup();
  await signup(body(), cfg, resend);
  const token = /confirm\?t=([\w.-]+)/.exec(fake.state.emails[0].text)![1];
  assert.equal(await confirm(token, cfg, resend), "/newsletter/confirmed?board=m5stick-s3&status=ok");
  assert.equal(fake.state.contacts.length, 1);
  assert.equal(await confirm("forged.token", cfg, resend), "/newsletter/confirmed?status=invalid");
});

test("a refused topic confirms nobody and says so", async () => {
  const { cfg, fake, resend } = setup();
  const lonely = { id: "fixture-board-lonely", name: "Lonely" };
  await signup({ email: "a@example.com", board: lonely.id, board_name: lonely.name, board_sig: signBoard(lonely, cfg.secret),
    consent: true, website: "" }, cfg, resend);
  const token = /confirm\?t=([\w.-]+)/.exec(fake.state.emails[0].text)![1];
  assert.equal(await confirm(token, cfg, resend), "/newsletter/confirmed?board=fixture-board-lonely&status=error");
  assert.equal(fake.state.contacts.length, 0);
});

test("on Vercel the newsletter runs only in Production: a preview never sends", () => {
  assert.equal(newsletterConfig({ ...ENV, VERCEL_ENV: "preview" }), null);
  assert.equal(newsletterConfig({ ...ENV, VERCEL_ENV: "development" }), null);
  assert.ok(newsletterConfig({ ...ENV, VERCEL_ENV: "production" }));
});

test("an owner-named reply-to mailbox rides on the confirmation email", async () => {
  const cfg = newsletterConfig({ ...ENV, NEWSLETTER_REPLY_TO: "hello@esp-atlas.com" })!;
  assert.equal(cfg.replyTo, "hello@esp-atlas.com");
  assert.equal(newsletterConfig({ ...ENV, NEWSLETTER_REPLY_TO: "not an address" })!.replyTo, undefined);
  const fake = createFakeResend();
  const resend = createResend({ apiKey: cfg.apiKey, from: cfg.from, replyTo: cfg.replyTo, base: "https://fake.resend", fetch: fake.fetch });
  await signup({ email: "a@example.com", board: BOARD.id, board_name: BOARD.name, board_sig: signBoard(BOARD, cfg.secret),
    consent: true, website: "" }, cfg, resend);
  assert.equal(fake.state.emails[0].reply_to, "hello@esp-atlas.com");
});
