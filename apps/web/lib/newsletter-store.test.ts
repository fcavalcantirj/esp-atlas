import { test } from "node:test";
import assert from "node:assert/strict";
import { createStore, openEmail, sealEmail, StoreError, subscriberId } from "./newsletter/store.ts";
import { createFakeResend, FAKE_KV_TOKEN } from "../tests/fixtures/newsletter-provider.mjs";

// SPEC-monetization.md §4 (owner 2026-12-01): the Resend key is send-only, so subscribers live in our own private store
// (Upstash Redis REST). The store never holds an address in clear: keys use an HMAC id, the value is AES-GCM sealed.
const SECRET = "test-secret-0123456789abcdef";

function setup() {
  const fake = createFakeResend();
  const store = createStore({ url: "https://fake.kv/kv", token: FAKE_KV_TOKEN, secret: SECRET, fetch: fake.fetch });
  return { fake, store };
}

test("an address is sealed, never stored in clear, and opens only with the same secret", () => {
  const sealed = sealEmail("A@Example.com", SECRET);
  assert.ok(!sealed.includes("Example"));
  assert.equal(openEmail(sealed, SECRET), "A@Example.com");
  assert.equal(openEmail(sealed, "another-secret-0123456789"), null);
  assert.equal(openEmail("garbage", SECRET), null);
  assert.notEqual(sealEmail("a@example.com", SECRET), sealEmail("a@example.com", SECRET));   // a fresh IV each time
});

test("the subscriber id is the same for any casing of the address and differs per secret", () => {
  assert.equal(subscriberId("A@Example.com", SECRET), subscriberId("a@example.com", SECRET));
  assert.notEqual(subscriberId("a@example.com", SECRET), subscriberId("a@example.com", "another-secret-0123456789"));
  assert.match(subscriberId("a@example.com", SECRET), /^[0-9a-f]{64}$/);
});

test("subscribe stores the sealed address under its id and links it to the board", async () => {
  const { fake, store } = setup();
  assert.equal(await store.subscribe("a@example.com", "board-a"), true);
  assert.equal(await store.subscribe("a@example.com", "board-b"), true);
  const id = subscriberId("a@example.com", SECRET);
  assert.deepEqual(await store.subscribers("board-a"), [id]);
  assert.deepEqual(fake.state.sets[`nl:s:${id}`].sort(), ["board-a", "board-b"]);
  assert.ok(!JSON.stringify(fake.state).includes("a@example.com"));
  assert.deepEqual([...(await store.emails([id])).entries()], [[id, "a@example.com"]]);
});

test("unsubscribing one board keeps the others; the last one deletes the address", async () => {
  const { fake, store } = setup();
  await store.subscribe("a@example.com", "board-a");
  await store.subscribe("a@example.com", "board-b");
  const id = subscriberId("a@example.com", SECRET);
  assert.equal(await store.unsubscribe(id, "board-a"), true);
  assert.deepEqual(await store.subscribers("board-a"), []);
  assert.ok(`nl:e:${id}` in fake.state.strings);
  assert.equal(await store.unsubscribe(id, "board-b"), true);
  assert.ok(!(`nl:e:${id}` in fake.state.strings));
  assert.equal(await store.unsubscribe(id, "board-b"), true);   // again: still fine, nothing left
});

// The dry run's store-wide count (2026-12-03: production showed 0 subscribers per board and nothing else to tell
// "nothing stored" from "stored under another board"). One sealed address per confirmed subscriber, counted with SCAN,
// which Redis pages (COUNT is a hint, so the fake answers in small pages): the count follows the cursor to the end.
test("count is the number of confirmed subscribers across every board, read through every SCAN page", async () => {
  const { store } = setup();
  assert.equal(await store.count(), 0);
  for (const e of ["a", "b", "c", "d", "e"]) await store.subscribe(`${e}@example.com`, "board-a");
  await store.subscribe("a@example.com", "board-b");
  await store.claim("2026-11-30", "board-a", subscriberId("a@example.com", SECRET));
  assert.equal(await store.count(), 5);
  await store.unsubscribe(subscriberId("e@example.com", SECRET), "board-a");
  assert.equal(await store.count(), 4);
});

test("a marker is claimed once per week, board and subscriber, and can be released", async () => {
  const { store } = setup();
  assert.equal(await store.claim("2026-11-30", "board-a", "id1"), true);
  assert.equal(await store.claim("2026-11-30", "board-a", "id1"), false);
  assert.equal(await store.claim("2026-12-07", "board-a", "id1"), true);
  assert.equal(await store.claimed("2026-11-30", "board-a", ["id1", "id2"]), 1);
  await store.release("2026-11-30", "board-a", ["id1"]);
  assert.equal(await store.claim("2026-11-30", "board-a", "id1"), true);
});

test("a store that refuses is an error naming the command and status, never a silent success", async () => {
  const fake = createFakeResend();
  const store = createStore({ url: "https://fake.kv/kv", token: "wrong", secret: SECRET, fetch: fake.fetch });
  assert.equal(await store.subscribe("a@example.com", "board-a"), false);
  await assert.rejects(store.subscribers("board-a"), (e: unknown) => e instanceof StoreError && e.message === "store: SMEMBERS (HTTP 401)");
});
