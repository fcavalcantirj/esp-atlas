import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildDigests, composeDigest, digestWeek, handleDigest, parseSeen, type DigestCatalog } from "./newsletter/digest.ts";
import { createStore, subscriberId } from "./newsletter/store.ts";
import { verifyUnsubscribeToken } from "./newsletter/token.ts";
import { createFakeResend, FAKE_KEY, FAKE_KV_TOKEN } from "../tests/fixtures/newsletter-provider.mjs";

// SPEC-monetization.md §7: the weekly digest runs on Vercel (one key), from docs/telemetry/recipes-seen.json, gated to
// production + CRON_SECRET, one email per confirmed subscriber (the key is send-only: POST /emails/batch), never twice in
// a week (a marker per week, board and subscriber in our store), with a dry run.

const SECRET = "cron-secret-0123456789";
const ENV = { VERCEL_ENV: "production", CRON_SECRET: SECRET, RESEND_API_KEY: FAKE_KEY, RESEND_API_BASE: "http://fake",
  NEWSLETTER_SIGNING_SECRET: "test-secret-0123456789abcdef", NEWSLETTER_FROM: "esp-atlas <news@example.com>",
  NEWSLETTER_REPLY_TO: "hello@example.com", NEWSLETTER_SITE_URL: "https://esp-atlas.test", KV_REST_API_URL: "http://fake/kv", KV_REST_API_TOKEN: FAKE_KV_TOKEN };
const MONDAY = new Date("2026-11-30T12:05:00Z");

const SEEN = {
  "board-a__fw-old": "2026-11-10",     // before the window
  "board-a__fw-1": "2026-11-23",       // first day of the window
  "board-a__fw-2": "2026-11-29",       // last day
  "board-b__fw-3": "2026-11-24",       // build-target
  "board-b__fw-4": "2026-11-25",
  "board-c__fw-5": "2026-11-26",       // nobody subscribed to board-c
  "board-a__fw-late": "2026-11-30",    // the Monday itself: next week's
  "board-z__fw-gone": "2026-11-26",    // not served (deleted or quarantined: the API does not list it)
};
const CATALOG: DigestCatalog = {
  recipes: [
    { id: "board-a__fw-old", board: "board-a", firmware: "fw-old", status: "known-good" },
    { id: "board-a__fw-1", board: "board-a", firmware: "fw-1", status: "known-good" },
    { id: "board-a__fw-2", board: "board-a", firmware: "fw-2", status: "reported" },
    { id: "board-b__fw-3", board: "board-b", firmware: "fw-3", status: "build-target" },
    { id: "board-b__fw-4", board: "board-b", firmware: "fw-4", status: "unverified" },
    { id: "board-c__fw-5", board: "board-c", firmware: "fw-5", status: "reported" },
    { id: "board-a__fw-late", board: "board-a", firmware: "fw-late", status: "reported" },
  ],
  boards: [{ id: "board-a", name: "Board A" }, { id: "board-b", name: "Board B" }, { id: "board-c", name: "Board C" }],
  firmware: [{ id: "fw-old", name: "Old" }, { id: "fw-1", name: "Beta" }, { id: "fw-2", name: "Alpha" }, { id: "fw-3", name: "Gamma" },
    { id: "fw-4", name: "Delta" }, { id: "fw-5", name: "Epsilon" }, { id: "fw-late", name: "Late" }],
};

async function fakeWithSubscribers(subs: [string, string][] = [["a@example.com", "board-a"], ["b@example.com", "board-a"],
  ["c@example.com", "board-b"]]) {
  const fake = createFakeResend();
  const store = createStore({ url: ENV.KV_REST_API_URL, token: FAKE_KV_TOKEN, secret: ENV.NEWSLETTER_SIGNING_SECRET, fetch: fake.fetch });
  for (const [email, board] of subs) await store.subscribe(email, board);
  return fake;
}

function call(fake: ReturnType<typeof createFakeResend>, over: Partial<Parameters<typeof handleDigest>[0]> = {}) {
  return handleDigest({ env: ENV, authorization: `Bearer ${SECRET}`, dryRun: false, now: MONDAY, paceMs: 0,
    loadSeen: () => SEEN, loadCatalog: async () => CATALOG, fetch: fake.fetch, ...over });
}

type Mail = { to: string[]; subject: string; text: string; html: string; from: string; reply_to?: string; headers: Record<string, string> };
const sent = (fake: ReturnType<typeof createFakeResend>): Mail[] => fake.state.emails;
const to = (fake: ReturnType<typeof createFakeResend>) => sent(fake).map((m) => `${m.to[0]} ${m.subject}`).sort();

test("the week is the Monday of the day the run happens and the seven days before it", () => {
  assert.deepEqual(digestWeek(new Date("2026-11-30T00:00:00Z")), { key: "2026-11-30", since: "2026-11-23", until: "2026-11-30" });
  assert.deepEqual(digestWeek(new Date("2026-12-03T18:00:00Z")), { key: "2026-11-30", since: "2026-11-23", until: "2026-11-30" });
  assert.deepEqual(digestWeek(new Date("2026-12-06T23:59:59Z")), { key: "2026-11-30", since: "2026-11-23", until: "2026-11-30" });
  assert.deepEqual(digestWeek(new Date("2026-12-07T00:00:00Z")), { key: "2026-12-07", since: "2026-11-30", until: "2026-12-07" });
});

test("the seen file is read strictly: anything malformed is no file", () => {
  assert.deepEqual(parseSeen({ version: 1, recipes: { "a__b": "2026-11-01" } }), { "a__b": "2026-11-01" });
  for (const bad of [null, [], { version: 2, recipes: {} }, { version: 1, recipes: [] }, { version: 1, recipes: { "a__b": "yesterday" } }]) {
    assert.equal(parseSeen(bad), null);
  }
});

test("a digest lists only served, non-build-target recipes first seen in the window, firmware by name", () => {
  const d = buildDigests(SEEN, CATALOG, digestWeek(MONDAY));
  assert.deepEqual(Object.keys(d), ["board-a", "board-b", "board-c"]);
  assert.deepEqual(d["board-a"], { board_name: "Board A", firmware: [
    { id: "fw-2", name: "Alpha", status: "reported" }, { id: "fw-1", name: "Beta", status: "known-good" }] });
  assert.deepEqual(d["board-b"].firmware.map((f) => f.id), ["fw-4"]);
  assert.deepEqual(buildDigests(SEEN, CATALOG, digestWeek(new Date("2026-12-07T12:00:00Z")))["board-a"].firmware.map((f) => f.id), ["fw-late"]);
});

test("the email is byte for byte the Python preview's (the shared fixture)", () => {
  const fx = JSON.parse(readFileSync(new URL("../../../scripts/fixtures/newsletter/digest-expected.json", import.meta.url), "utf8"));
  assert.ok(fx.cases.length >= 2);
  for (const c of fx.cases) assert.deepEqual(composeDigest(c.board, c.digest), c.expected);
});

test("outside production the route does not exist, whatever the secret", async () => {
  for (const VERCEL_ENV of ["preview", "development", undefined]) {
    const fake = await fakeWithSubscribers();
    const r = await call(fake, { env: { ...ENV, VERCEL_ENV } });
    assert.equal(r.status, 404);
    assert.equal(sent(fake).length, 0);
  }
});

test("only Vercel's Bearer CRON_SECRET gets in; an unset or short secret rejects everything", async () => {
  const cases: [Record<string, string | undefined>, string | null][] = [
    [ENV, null], [ENV, "Bearer wrong-secret-0123456789"], [ENV, SECRET], [ENV, `bearer ${SECRET}`], [ENV, `Bearer ${SECRET} `],
    [{ ...ENV, CRON_SECRET: undefined }, "Bearer undefined"], [{ ...ENV, CRON_SECRET: "" }, "Bearer "],
    [{ ...ENV, CRON_SECRET: "short" }, "Bearer short"],
  ];
  for (const [env, authorization] of cases) {
    const fake = await fakeWithSubscribers();
    const r = await call(fake, { env, authorization });
    assert.equal(r.status, 401, `${authorization}`);
    assert.equal(sent(fake).length, 0);
  }
});

test("the newsletter off (no key or no store) is a 503, and a missing seen file is a 503: nothing sent", async () => {
  for (const env of [{ ...ENV, RESEND_API_KEY: undefined }, { ...ENV, KV_REST_API_TOKEN: undefined }]) {
    const fake = await fakeWithSubscribers();
    assert.equal((await call(fake, { env })).status, 503);
    assert.equal(sent(fake).length, 0);
  }
  const fake = await fakeWithSubscribers();
  assert.equal((await call(fake, { loadSeen: () => null })).status, 503);
  assert.equal(sent(fake).length, 0);
});

test("the dry run returns the plan with subscriber counts, sends nothing and claims nothing", async () => {
  const fake = await fakeWithSubscribers();
  const before = JSON.stringify(fake.state.strings);
  const r = await call(fake, { dryRun: true });
  assert.equal(r.status, 200);
  assert.equal(r.body.week, "2026-11-30");
  assert.equal(r.body.store_subscribers, 3);   // store-wide, whatever the board: a number, never an id or address
  assert.deepEqual(r.body.plan.map((p: { board: string; subscribers: number; already_sent: number }) =>
    [p.board, p.subscribers, p.already_sent]), [["board-a", 2, 0], ["board-b", 1, 0], ["board-c", 0, 0]]);
  assert.equal(r.body.plan[0].subject, "New firmware for Board A: Alpha, Beta");
  assert.equal(sent(fake).length, 0);
  assert.equal(JSON.stringify(fake.state.strings), before);
});

test("one email per confirmed subscriber of each board with new firmware, with its own one-click unsubscribe", async () => {
  const fake = await fakeWithSubscribers();
  const r = await call(fake);
  assert.equal(r.status, 200);
  assert.deepEqual(to(fake), ["a@example.com New firmware for Board A: Alpha, Beta", "b@example.com New firmware for Board A: Alpha, Beta",
    "c@example.com New firmware for Board B: Delta"]);
  assert.deepEqual(r.body.sent, [{ board: "board-a", recipients: 2 }, { board: "board-b", recipients: 1 }]);
  assert.deepEqual(r.body.skipped, [{ board: "board-c", why: "no subscribers" }]);
  assert.deepEqual(fake.state.batches.map((b: { size: number }) => b.size), [2, 1]);
  const m = sent(fake).find((x) => x.to[0] === "a@example.com")!;
  assert.equal(m.from, "esp-atlas <news@example.com>");
  assert.equal(m.reply_to, "hello@example.com");
  assert.equal(m.headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click");
  const header = /^<https:\/\/esp-atlas\.test\/api\/newsletter\/unsubscribe\?t=([\w.-]+)>$/.exec(m.headers["List-Unsubscribe"]);
  assert.ok(header, m.headers["List-Unsubscribe"]);
  assert.deepEqual(verifyUnsubscribeToken(header[1], ENV.NEWSLETTER_SIGNING_SECRET),
    { ok: true, id: subscriberId("a@example.com", ENV.NEWSLETTER_SIGNING_SECRET), board: "board-a" });
  const page = `https://esp-atlas.test/newsletter/unsubscribe?t=${header[1]}`;
  assert.ok(m.text.includes(`One click to stop: ${page}`));
  assert.ok(m.html.includes(`<a href="${page}">Unsubscribe</a>`));
  assert.ok(!m.text.includes("RESEND_UNSUBSCRIBE_URL") && !m.html.includes("RESEND_UNSUBSCRIBE_URL"));
});

test("a re-run the same week (Vercel can repeat a run, and the catch-up call always comes) sends nothing", async () => {
  const fake = await fakeWithSubscribers();
  await call(fake);
  const r = await call(fake, { now: new Date("2026-11-30T18:10:00Z") });
  assert.equal(r.status, 200);
  assert.equal(sent(fake).length, 3);
  assert.deepEqual(r.body.sent, []);
  assert.deepEqual(r.body.skipped, [{ board: "board-a", why: "already sent this week" }, { board: "board-b", why: "already sent this week" },
    { board: "board-c", why: "no subscribers" }]);
});

test("two runs at the same moment send each subscriber one email", async () => {
  const fake = await fakeWithSubscribers();
  const [x, y] = await Promise.all([call(fake), call(fake)]);
  assert.equal(x.status, 200);
  assert.equal(y.status, 200);
  assert.equal(sent(fake).length, 3);
});

test("a refused batch names Resend's status, sends nothing for that board, and a re-run finishes the job", async () => {
  const fake = await fakeWithSubscribers();
  const failing = (async (input: string | URL | Request, init?: RequestInit) => {
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    if (Array.isArray(body) && body[0]?.subject?.includes("Board A")) {
      return new Response(JSON.stringify({ statusCode: 429, message: "x", name: "daily_quota_exceeded" }), { status: 429 });
    }
    return fake.fetch(input as string, init);
  }) as typeof fetch;
  const r = await call(fake, { fetch: failing });
  assert.equal(r.status, 502);
  assert.deepEqual(r.body.errors, [{ board: "board-a", error: "resend: batch (HTTP 429 daily_quota_exceeded)" }]);
  assert.deepEqual(to(fake), ["c@example.com New firmware for Board B: Delta"]);
  const again = await call(fake);
  assert.equal(again.status, 200);
  assert.equal(sent(fake).length, 3);
});

test("a store that refuses is a 502 naming the command and status: nothing sent", async () => {
  const fake = await fakeWithSubscribers();
  const r = await call(fake, { env: { ...ENV, KV_REST_API_TOKEN: "wrong" } });
  assert.equal(r.status, 502);
  assert.equal(r.body.error, "store: SMEMBERS (HTTP 401)");
  assert.equal(sent(fake).length, 0);
});

test("a subscriber who left between the list and the send is skipped, never mailed", async () => {
  const fake = await fakeWithSubscribers([["a@example.com", "board-a"]]);
  delete fake.state.strings[`nl:e:${subscriberId("a@example.com", ENV.NEWSLETTER_SIGNING_SECRET)}`];
  const r = await call(fake);
  assert.equal(r.status, 200);
  assert.equal(sent(fake).length, 0);
});
