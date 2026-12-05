import { test } from "node:test";
import assert from "node:assert/strict";
import { confirm, newsletterConfig, signup, unsubscribe } from "./newsletter/handlers.ts";
import { createResend } from "./newsletter/resend.ts";
import { createStore, subscriberId } from "./newsletter/store.ts";
import { signBoard, signUnsubscribeToken } from "./newsletter/token.ts";
import { createFakeResend, FAKE_KEY, FAKE_KV_TOKEN } from "../tests/fixtures/newsletter-provider.mjs";

// SPEC-monetization.md §4: the signup route sends only a confirmation email (nothing stored); the confirm route stores
// the subscriber in our own store (the Resend key is send-only); unsubscribe removes it; every refusal is explicit,
// nothing about the address is logged.
const ENV = { RESEND_API_KEY: FAKE_KEY, NEWSLETTER_SIGNING_SECRET: "test-secret-0123456789abcdef",
  NEWSLETTER_FROM: "esp-atlas <news@example.com>", NEWSLETTER_SITE_URL: "https://esp-atlas.test",
  KV_REST_API_URL: "https://fake.kv/kv", KV_REST_API_TOKEN: FAKE_KV_TOKEN };
const BOARD = { id: "m5stick-s3", name: "M5StickS3" };

function setup(kvToken = FAKE_KV_TOKEN) {
  const cfg = newsletterConfig(ENV)!;
  const fake = createFakeResend();
  const resend = createResend({ apiKey: cfg.apiKey, from: cfg.from, base: "https://fake.resend", fetch: fake.fetch });
  const store = createStore({ url: cfg.store.url, token: kvToken, secret: cfg.secret, fetch: fake.fetch });
  const body = (over: Record<string, unknown> = {}) => ({ email: "a@example.com", board: BOARD.id, board_name: BOARD.name,
    board_sig: signBoard(BOARD, cfg.secret), consent: true, website: "", ...over });
  return { cfg, fake, resend, store, body };
}

test("the feature is off unless the key, a 16+ character secret, a sender and the store are all set", () => {
  assert.ok(newsletterConfig(ENV));
  for (const missing of ["RESEND_API_KEY", "NEWSLETTER_SIGNING_SECRET", "NEWSLETTER_FROM", "KV_REST_API_URL", "KV_REST_API_TOKEN"]) {
    assert.equal(newsletterConfig({ ...ENV, [missing]: "" }), null, missing);
  }
  assert.equal(newsletterConfig({ ...ENV, NEWSLETTER_SIGNING_SECRET: "short" }), null);
  assert.equal(newsletterConfig({ ...ENV, KV_REST_API_URL: "not a url" }), null);
});

test("a valid signup mails one confirmation link and stores nothing", async () => {
  const { cfg, fake, resend, body } = setup();
  assert.deepEqual(await signup(body(), cfg, resend), { status: 202, body: { status: "check_inbox" } });
  assert.equal(fake.state.emails.length, 1);
  assert.deepEqual(fake.state.strings, {});
  assert.deepEqual(fake.state.sets, {});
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

test("the emailed link stores the subscriber on confirm and lands on the confirmed page", async () => {
  const { cfg, fake, resend, store, body } = setup();
  await signup(body(), cfg, resend);
  const token = /confirm\?t=([\w.-]+)/.exec(fake.state.emails[0].text)![1];
  assert.equal(await confirm(token, cfg, store), "/newsletter/confirmed?board=m5stick-s3&status=ok");
  assert.deepEqual(await store.subscribers(BOARD.id), [subscriberId("a@example.com", cfg.secret)]);
  assert.equal(await confirm("forged.token", cfg, store), "/newsletter/confirmed?status=invalid");
});

test("a store that refuses confirms nobody and says so", async () => {
  const { cfg, fake, resend, body } = setup();
  const broken = setup("wrong-token").store;
  await signup(body(), cfg, resend);
  const token = /confirm\?t=([\w.-]+)/.exec(fake.state.emails[0].text)![1];
  assert.equal(await confirm(token, cfg, broken), "/newsletter/confirmed?board=m5stick-s3&status=error");
  assert.deepEqual(fake.state.sets, {});
});

test("an unsubscribe link removes that board only, and a forged one removes nothing", async () => {
  const { cfg, store } = setup();
  await store.subscribe("a@example.com", BOARD.id);
  await store.subscribe("a@example.com", "other-board");
  const id = subscriberId("a@example.com", cfg.secret);
  assert.equal(await unsubscribe("forged.token", cfg, store), "/newsletter/confirmed?status=invalid");
  assert.equal(await unsubscribe(signUnsubscribeToken({ id, board: BOARD.id }, cfg.secret), cfg, store),
    "/newsletter/confirmed?board=m5stick-s3&status=unsubscribed");
  assert.deepEqual(await store.subscribers(BOARD.id), []);
  assert.deepEqual(await store.subscribers("other-board"), [id]);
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

// One confirmation email per address per UTC hour (2026-12-05): every repeat of a valid signed form used to send another
// email (Resend Free allows 100 a day). The send now carries a Resend idempotency key derived from the address (HMAC)
// and the hour, so Resend sends the hour's first email once; nothing is stored on our side.
const HOUR = 3_600_000;
const T0 = Date.UTC(2026, 11, 5, 20, 10);

test("the same signup twice in one UTC hour sends one confirmation email, and both replies say check your inbox", async () => {
  const { cfg, fake, resend, body } = setup();
  const first = await signup(body(), cfg, resend, T0);
  const again = await signup(body(), cfg, resend, T0 + 40 * 60_000);
  assert.deepEqual([first.status, again.status], [202, 202]);
  assert.equal(fake.state.emails.length, 1);
});

test("the next UTC hour sends a fresh confirmation", async () => {
  const { cfg, fake, resend, body } = setup();
  await signup(body(), cfg, resend, T0);
  assert.equal((await signup(body(), cfg, resend, T0 + HOUR)).status, 202);
  assert.equal(fake.state.emails.length, 2);
});

test("another board for the same address in the same hour sends nothing new and still says check your inbox", async () => {
  const { cfg, fake, resend, body } = setup();
  const other = { id: "xiao-esp32s3", name: "XIAO ESP32S3" };
  const first = await signup(body(), cfg, resend, T0);
  const second = await signup(body({ board: other.id, board_name: other.name, board_sig: signBoard(other, cfg.secret) }),
    cfg, resend, T0 + 5 * 60_000);
  assert.deepEqual([first.status, second.status], [202, 202]);
  assert.equal(fake.state.emails.length, 1);
});
