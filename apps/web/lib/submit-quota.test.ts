import { test } from "node:test";
import assert from "node:assert/strict";
import { takeSubmissionSlot, SUBMISSION_QUOTA_SCRIPT } from "./submit-quota.ts";

const cfg = { url: "https://quota.example", token: "synthetic-token" };
const secret = "synthetic-secret";

test("quota transport uses one authenticated atomic operation without exposing the address", async () => {
  const bodies: string[][] = [];
  const mock: typeof fetch = async (input, init) => {
    assert.equal(input, "https://quota.example/");
    assert.equal(init?.method, "POST");
    assert.equal(init?.redirect, "error");
    assert.equal(init?.cache, "no-store");
    assert.equal(new Headers(init?.headers).get("authorization"), "Bearer synthetic-token");
    assert.ok(init?.signal instanceof AbortSignal);
    bodies.push(JSON.parse(String(init?.body)));
    return Response.json({ result: [1, 0] });
  };
  for (const ip of ["192.0.2.1", "192.0.2.1", "192.0.2.2"]) {
    assert.deepEqual(await takeSubmissionSlot(ip, secret, cfg, mock), { status: "allowed" });
  }
  for (const body of bodies) {
    assert.deepEqual(body.slice(0, 3), ["EVAL", SUBMISSION_QUOTA_SCRIPT, "1"]);
    assert.match(body[3], /^submit:quota:v1:[0-9a-f]{64}$/);
    assert.deepEqual(body.slice(4, 6), ["5", "3600000"]);
    assert.equal(JSON.stringify(body).includes("192.0.2."), false);
    assert.equal(JSON.stringify(body).includes(secret), false);
  }
  assert.equal(bodies[0][3], bodies[1][3]);
  assert.notEqual(bodies[0][3], bodies[2][3]);
  assert.notEqual(bodies[0][6], bodies[1][6]);
});

test("missing or unsafe quota configuration makes no outbound call", async () => {
  let calls = 0;
  const mock: typeof fetch = async () => { calls++; throw Error("unexpected fetch"); };
  for (const config of [{}, { url: cfg.url }, { token: cfg.token }, { ...cfg, token: " " },
    ...["http://quota.example", "https://user:pass@quota.example", "https://quota.example/path", "https://quota.example/?token=x", "https://quota.example/#x", "invalid"].map(url => ({ ...cfg, url }))]) {
    assert.deepEqual(await takeSubmissionSlot("192.0.2.1", secret, config, mock), { status: "unavailable" });
  }
  assert.equal(calls, 0);
});

test("quota refuses malformed or failed provider results without a local fallback", async () => {
  for (const data of [null, [], true, {}, { result: true }, { result: [1] }, { result: ["1", 0] },
    { result: [1, 1] }, { result: [0, 0] }, { result: [0, -1] }, { result: [0, 3_600_001] },
    { result: [0, 1.5] }, { result: [0, "1000"] }, { result: [1, 0], error: "private details" }]) {
    assert.deepEqual(await takeSubmissionSlot("192.0.2.1", secret, cfg, async () => Response.json(data)), { status: "unavailable" });
  }
  for (const status of [302, 401, 429, 500]) {
    assert.deepEqual(await takeSubmissionSlot("192.0.2.1", secret, cfg, async () => new Response("private details", { status })), { status: "unavailable" });
  }
  for (const mock of [async () => new Response("not JSON"), async () => { throw Error("private details"); }]) {
    assert.deepEqual(await takeSubmissionSlot("192.0.2.1", secret, cfg, mock), { status: "unavailable" });
  }
});

test("quota rounds retry delay up to a positive whole second", async () => {
  for (const [ms, seconds] of [[1, 1], [1000, 1], [1001, 2], [3_600_000, 3600]]) {
    assert.deepEqual(await takeSubmissionSlot("192.0.2.1", secret, cfg, async () => Response.json({ result: [0, ms] })),
      { status: "limited", retryAfter: seconds });
  }
});
