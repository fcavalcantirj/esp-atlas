import { test } from "node:test";
import assert from "node:assert/strict";
import { signConfirmToken, signUnsubscribeToken, verifyConfirmToken, verifyUnsubscribeToken } from "./newsletter/token.ts";

// SPEC-monetization.md §4: Resend has no built-in double opt-in, so our signup route mails a signed confirmation link and
// only the confirm route (with a valid, unexpired signature) creates the contact.
const SECRET = "test-secret-0123456789abcdef";
const NOW = Date.UTC(2026, 10, 30, 12, 0, 0);

test("a signed token verifies back to its email and board", () => {
  const t = signConfirmToken({ email: "a@example.com", board: "m5stick-s3" }, SECRET, NOW);
  assert.deepEqual(verifyConfirmToken(t, SECRET, NOW + 60_000), { ok: true, email: "a@example.com", board: "m5stick-s3" });
});

test("a token expires after 48 hours", () => {
  const t = signConfirmToken({ email: "a@example.com", board: "m5stick-s3" }, SECRET, NOW);
  assert.deepEqual(verifyConfirmToken(t, SECRET, NOW + 48 * 3600_000 + 1), { ok: false, reason: "expired" });
});

test("a tampered payload, a wrong secret or garbage never verifies", () => {
  const t = signConfirmToken({ email: "a@example.com", board: "m5stick-s3" }, SECRET, NOW);
  const [payload, sig] = t.split(".");
  const forged = Buffer.from(JSON.stringify({ e: "b@example.com", b: "m5stick-s3", x: NOW + 1e9 })).toString("base64url");
  assert.equal(verifyConfirmToken(`${forged}.${sig}`, SECRET, NOW).ok, false);
  assert.equal(verifyConfirmToken(`${payload}.${sig}x`, SECRET, NOW).ok, false);
  assert.equal(verifyConfirmToken(t, "another-secret-0123456789", NOW).ok, false);
  for (const bad of ["", "abc", "a.b.c", ".", `${payload}.`]) assert.equal(verifyConfirmToken(bad, SECRET, NOW).ok, false, bad);
});

test("signing refuses a short secret, a bad email or a bad board id", () => {
  assert.throws(() => signConfirmToken({ email: "a@example.com", board: "x" }, "short", NOW));
  assert.throws(() => signConfirmToken({ email: "not-an-email", board: "x" }, SECRET, NOW));
  assert.throws(() => signConfirmToken({ email: "a@example.com", board: "../x" }, SECRET, NOW));
});

test("a board signed at render verifies; a forged id, a changed name or another secret does not", async () => {
  const { signBoard, verifyBoard } = await import("./newsletter/token.ts");
  const b = { id: "m5stick-s3", name: "M5StickS3" };
  const sig = signBoard(b, SECRET);
  assert.equal(verifyBoard(b, sig, SECRET), true);
  assert.equal(verifyBoard({ ...b, id: "xiao-esp32s3" }, sig, SECRET), false);
  assert.equal(verifyBoard({ ...b, name: "Buy cheap pills" }, sig, SECRET), false);
  assert.equal(verifyBoard(b, `${sig}x`, SECRET), false);
  assert.equal(verifyBoard(b, sig, "another-secret-0123456789"), false);
  assert.equal(verifyBoard({ id: "../x", name: "x" }, sig, SECRET), false);
});

// The unsubscribe link (owner 2026-12-01: our own one-click unsubscribe). It names the subscriber by its store id, never
// the address, never expires, and is signed apart from the confirm link so neither token stands in for the other.
const ID = "a".repeat(64);

test("an unsubscribe token verifies back to its subscriber id and board, and never expires", () => {
  const t = signUnsubscribeToken({ id: ID, board: "m5stick-s3" }, SECRET);
  assert.ok(!t.includes("example"));
  assert.deepEqual(verifyUnsubscribeToken(t, SECRET), { ok: true, id: ID, board: "m5stick-s3" });
});

test("an unsubscribe token refuses a tampered payload, another secret, and a confirm token", () => {
  const t = signUnsubscribeToken({ id: ID, board: "m5stick-s3" }, SECRET);
  const [payload, sig] = t.split(".");
  const other = Buffer.from(JSON.stringify({ i: ID, b: "xiao-esp32s3" })).toString("base64url");
  assert.deepEqual(verifyUnsubscribeToken(`${other}.${sig}`, SECRET), { ok: false });
  assert.deepEqual(verifyUnsubscribeToken(`${payload}.${sig}`, "another-secret-0123456789"), { ok: false });
  const confirmToken = signConfirmToken({ email: "a@example.com", board: "m5stick-s3" }, SECRET, NOW);
  assert.deepEqual(verifyUnsubscribeToken(confirmToken, SECRET), { ok: false });
  assert.equal(verifyConfirmToken(t, SECRET, NOW).ok, false);
});
