import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildDigests, composeDigest, digestWeek, handleDigest, parseSeen, type DigestCatalog } from "./newsletter/digest.ts";
import { createFakeResend, FAKE_KEY } from "../tests/fixtures/newsletter-provider.mjs";

// SPEC-monetization.md §7: the weekly digest runs on Vercel (one key), from docs/telemetry/recipes-seen.json, gated to
// production + CRON_SECRET, idempotent per week by a Resend-side marker (the Broadcast's name), with a dry run.

const SECRET = "cron-secret-0123456789";
const ENV = { VERCEL_ENV: "production", CRON_SECRET: SECRET, RESEND_API_KEY: FAKE_KEY, RESEND_API_BASE: "http://fake",
  NEWSLETTER_SIGNING_SECRET: "test-secret-0123456789abcdef", NEWSLETTER_FROM: "esp-atlas <news@example.com>",
  NEWSLETTER_REPLY_TO: "hello@example.com" };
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

function fakeWithSubscribers(boards = ["board-a", "board-b"]) {
  const fake = createFakeResend();
  fake.state.segments.push({ id: "seg_1", name: "esp-atlas newsletter" });
  for (const b of boards) fake.state.topics.push({ id: `topic_${b}`, name: `board:${b}` });
  return fake;
}

function call(fake: ReturnType<typeof createFakeResend>, over: Partial<Parameters<typeof handleDigest>[0]> = {}) {
  return handleDigest({ env: ENV, authorization: `Bearer ${SECRET}`, dryRun: false, now: MONDAY, paceMs: 0,
    loadSeen: () => SEEN, loadCatalog: async () => CATALOG, fetch: fake.fetch, ...over });
}

const sent = (fake: ReturnType<typeof createFakeResend>) => fake.state.broadcasts.filter((b: { status: string }) => b.status !== "draft");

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
    const fake = fakeWithSubscribers();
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
    const fake = fakeWithSubscribers();
    const r = await call(fake, { env, authorization });
    assert.equal(r.status, 401, `${authorization}`);
    assert.equal(fake.state.broadcasts.length, 0);
  }
});

test("the newsletter off (no key) is a 503, and a missing seen file is a 503: nothing sent", async () => {
  let fake = fakeWithSubscribers();
  assert.equal((await call(fake, { env: { ...ENV, RESEND_API_KEY: undefined } })).status, 503);
  fake = fakeWithSubscribers();
  assert.equal((await call(fake, { loadSeen: () => null })).status, 503);
  assert.equal(fake.state.broadcasts.length, 0);
});

test("the dry run returns the plan and never writes to Resend", async () => {
  const fake = fakeWithSubscribers();
  const calls: string[] = [];
  const spy = async (input: string | URL | Request, init?: RequestInit) => { calls.push(init?.method ?? "GET"); return fake.fetch(input, init); };
  const r = await call(fake, { dryRun: true, fetch: spy as typeof fetch });
  assert.equal(r.status, 200);
  assert.equal(r.body.week, "2026-11-30");
  assert.deepEqual(r.body.plan.map((p: { board: string; topic: boolean }) => [p.board, p.topic]), [["board-a", true], ["board-b", true], ["board-c", false]]);
  assert.equal(r.body.plan[0].subject, "New firmware for Board A: Alpha, Beta");
  assert.deepEqual([...new Set(calls)], ["GET"]);
  assert.equal(fake.state.broadcasts.length, 0);
});

test("one Broadcast per board with a topic, named for the week, from the one key; boards nobody follows are skipped", async () => {
  const fake = fakeWithSubscribers();
  const r = await call(fake);
  assert.equal(r.status, 200);
  const out = sent(fake);
  assert.deepEqual(out.map((b: { name: string }) => b.name), ["digest 2026-11-30 board:board-a", "digest 2026-11-30 board:board-b"]);
  const a = out[0];
  assert.equal(a.segment_id, "seg_1");
  assert.equal(a.topic_id, "topic_board-a");
  assert.equal(a.from, "esp-atlas <news@example.com>");
  assert.deepEqual(a.reply_to, ["hello@example.com"]);
  assert.equal(a.subject, "New firmware for Board A: Alpha, Beta");
  assert.ok(a.html.includes("{{{RESEND_UNSUBSCRIBE_URL}}}"));
  assert.deepEqual(r.body.skipped, [{ board: "board-c", why: "no topic" }]);
  assert.equal(fake.state.broadcasts.filter((b: { status: string }) => b.status === "draft").length, 0);
});

test("a re-run the same week (Vercel can repeat a run, and the catch-up call always comes) sends nothing", async () => {
  const fake = fakeWithSubscribers();
  await call(fake);
  const r = await call(fake, { now: new Date("2026-11-30T18:10:00Z") });
  assert.equal(r.status, 200);
  assert.equal(sent(fake).length, 2);
  assert.deepEqual(r.body.sent, []);
  assert.equal(fake.state.broadcasts.filter((b: { status: string }) => b.status === "draft").length, 0);
});

test("two runs at the same moment send one Broadcast per board", async () => {
  const fake = fakeWithSubscribers();
  const [x, y] = await Promise.all([call(fake), call(fake)]);
  assert.equal(x.status, 200);
  assert.equal(y.status, 200);
  assert.equal(sent(fake).length, 2);
  assert.equal(fake.state.broadcasts.filter((b: { status: string }) => b.status === "draft").length, 0);
});

test("a draft a crashed run left behind is sent once, not duplicated", async () => {
  const fake = fakeWithSubscribers(["board-a"]);
  fake.state.broadcasts.push({ id: "broadcast_left", name: "digest 2026-11-30 board:board-a", status: "draft",
    created_at: "2026-11-30T12:00:00.000Z", segment_id: "seg_1", topic_id: "topic_board-a", from: "x <x@example.com>", subject: "s" });
  const r = await call(fake);
  assert.equal(r.status, 200);
  assert.deepEqual(sent(fake).map((b: { id: string }) => b.id), ["broadcast_left"]);
  assert.equal(fake.state.broadcasts.length, 1);
});

test("a provider error is a 502 naming the board; the other boards still go, and a re-run finishes the job", async () => {
  const fake = fakeWithSubscribers();
  const failing = async (input: string | URL | Request, init?: RequestInit) => {
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    if (init?.method === "POST" && body.topic_id === "topic_board-a") return new Response("{}", { status: 500 });
    return fake.fetch(input, init);
  };
  const r = await call(fake, { fetch: failing as typeof fetch });
  assert.equal(r.status, 502);
  assert.deepEqual(r.body.errors.map((e: { board: string }) => e.board), ["board-a"]);
  assert.deepEqual(sent(fake).map((b: { name: string }) => b.name), ["digest 2026-11-30 board:board-b"]);
  const again = await call(fake);
  assert.equal(again.status, 200);
  assert.deepEqual(sent(fake).map((b: { name: string }) => b.name).sort(), ["digest 2026-11-30 board:board-a", "digest 2026-11-30 board:board-b"]);
});

// A Resend error body, as the live API answers (probed 2026-12-01: {"statusCode":401,"message":"Missing API Key",
// "name":"missing_api_key"}). The first production dry run said only "resend: segments": the cause was invisible.
const refusal = (status: number, name: string, message = "a message that may echo input") =>
  new Response(JSON.stringify({ statusCode: status, message, name }), { status, headers: { "content-type": "application/json" } });

function failingOn(fake: ReturnType<typeof createFakeResend>, when: (method: string, path: string, body: Record<string, unknown>) => Response | "throw" | null) {
  return (async (input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url);
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    const hit = when(init?.method ?? "GET", url.pathname, body);
    if (hit === "throw") throw new TypeError("fetch failed");
    return hit ?? fake.fetch(input as string, init);
  }) as typeof fetch;
}

test("a Resend refusal names its HTTP status and Resend's error name, never its message or the key", async () => {
  const fake = fakeWithSubscribers();
  const fetch = failingOn(fake, (m, p) => (m === "GET" && p === "/segments"
    ? refusal(401, "restricted_api_key", "This API key is restricted to only send emails.") : null));
  const r = await call(fake, { fetch, dryRun: true });
  assert.equal(r.status, 502);
  assert.equal(r.body.error, "resend: segments (HTTP 401 restricted_api_key)");
  assert.ok(!JSON.stringify(r.body).includes("restricted to only send"));
  assert.ok(!JSON.stringify(r.body).includes(FAKE_KEY));
});

test("an error name that is not a plain code is left out: nothing else from the body reaches the reply", async () => {
  const fake = fakeWithSubscribers();
  const fetch = failingOn(fake, (m, p) => (m === "GET" && p === "/topics" ? refusal(403, `<b>x</b> ${FAKE_KEY}`) : null));
  const r = await call(fake, { fetch, dryRun: true });
  assert.equal(r.status, 502);
  assert.equal(r.body.error, "resend: topics (HTTP 403)");
});

test("a network failure, and a 2xx that is not a list, each say so", async () => {
  const down = fakeWithSubscribers();
  const r1 = await call(down, { dryRun: true, fetch: failingOn(down, (_m, p) => (p === "/broadcasts" ? "throw" : null)) });
  assert.equal(r1.body.error, "resend: broadcasts (network error or timeout)");
  const odd = fakeWithSubscribers();
  const r2 = await call(odd, { dryRun: true, fetch: failingOn(odd, (_m, p) => (p === "/segments"
    ? new Response(JSON.stringify({ object: "list" }), { status: 200 }) : null)) });
  assert.equal(r2.body.error, "resend: segments (HTTP 200, unexpected body)");
});

test("a refused draft or send names the status and Resend's error name, per board", async () => {
  const fake = fakeWithSubscribers();
  const fetch = failingOn(fake, (m, p, body) => {
    if (m === "POST" && p === "/broadcasts" && body.topic_id === "topic_board-a") return refusal(422, "validation_error");
    if (m === "POST" && p.endsWith("/send")) return refusal(429, "rate_limit_exceeded");
    return null;
  });
  const r = await call(fake, { fetch });
  assert.equal(r.status, 502);
  assert.deepEqual(r.body.errors, [
    { board: "board-a", error: "resend: create (HTTP 422 validation_error)" },
    { board: "board-b", error: "resend: send refused for digest 2026-11-30 board:board-b (HTTP 429 rate_limit_exceeded)" },
  ]);
  assert.equal(sent(fake).length, 0);
});

test("no segment yet (nobody ever confirmed): nothing to send", async () => {
  const fake = createFakeResend();
  const r = await call(fake);
  assert.equal(r.status, 200);
  assert.equal(fake.state.broadcasts.length, 0);
});
