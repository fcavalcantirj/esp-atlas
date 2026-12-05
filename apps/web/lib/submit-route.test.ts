import { test } from "node:test";
import assert from "node:assert/strict";
import { POST } from "../app/api/submit/route.ts";

test("submission route enforces its input and upstream boundary", async (t) => {
  const names = ["SUBMIT_GITHUB_TOKEN", "TURNSTILE_SECRET_KEY"];
  const old = names.map((name) => process.env[name]);
  const realFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = realFetch;
    names.forEach((name, i) => {
      if (old[i] === undefined) delete process.env[name];
      else process.env[name] = old[i];
    });
  });
  for (const name of names) process.env[name] = "synthetic-test-only";
  let serial = 0;
  const valid = { repo: "https://github.com/example/firmware", turnstile: "test-token" };

  async function run(body: unknown, replies: (Response | Error)[]) {
    const calls: string[] = [];
    globalThis.fetch = async (url) => {
      calls.push(String(url));
      const next = replies.shift();
      assert.ok(next, "unexpected outbound request");
      if (next instanceof Error) throw next;
      return next;
    };
    const response = await POST(new Request("http://localhost/api/submit", {
      method: "POST", headers: { "content-type": "application/json", "x-forwarded-for": `192.0.2.${++serial}` },
      body: JSON.stringify(body),
    }));
    return { response, calls, body: await response.json() };
  }
  const verified = () => Response.json({ success: true });
  const publicRepo = () => Response.json({ private: false, archived: false, full_name: "example/firmware" });

  await t.test("unconfigured submissions remain unavailable without fetch", async () => {
    delete process.env.SUBMIT_GITHUB_TOKEN;
    try {
      const r = await run(valid, []);
      assert.equal(r.response.status, 503);
      assert.equal(r.calls.length, 0);
    } finally {
      process.env.SUBMIT_GITHUB_TOKEN = "synthetic-test-only";
    }
  });
  await t.test("malformed JSON returns 400 before fetch", async () => {
    let calls = 0;
    globalThis.fetch = async () => { calls++; throw new Error("unexpected fetch"); };
    const response = await POST(new Request("http://localhost/api/submit", { method: "POST", body: "{" }));
    assert.equal(response.status, 400);
    assert.equal(calls, 0);
  });
  await t.test("non-object inputs return 400 without external calls", async () => {
    for (const input of [null, [], 4, true, "text"]) {
      const r = await run(input, []);
      assert.equal(r.response.status, 400);
      assert.equal(r.calls.length, 0);
    }
  });
  await t.test("private repo cannot create a public submission", async () => {
    const r = await run(valid, [verified(), Response.json({ private: true })]);
    assert.equal(r.response.status, 404);
    assert.equal(r.calls.length, 2);
  });
  await t.test("unknown visibility fails closed", async () => {
    for (const metadata of [{}, { private: "false" }, null]) {
      const r = await run(valid, [verified(), Response.json(metadata)]);
      assert.equal(r.response.status, 502);
      assert.equal(r.calls.length, 2);
    }
  });
  await t.test("upstream exceptions return a generic error", async () => {
    for (const replies of [
      [new Error("secret upstream detail")],
      [verified(), new Error("secret upstream detail")],
      [new Response("not json")],
      [verified(), new Response("not json")],
    ]) {
      const r = await run(valid, replies);
      assert.equal(r.response.status, 502);
      assert.equal(JSON.stringify(r.body).includes("secret upstream detail"), false);
    }
  });
  await t.test("failed bot verification never reaches GitHub", async () => {
    const r = await run(valid, [Response.json({ success: false })]);
    assert.equal(r.response.status, 403);
    assert.equal(r.calls.length, 1);
  });
  await t.test("a public repository creates one issue", async () => {
    const r = await run(valid, [verified(), publicRepo(), Response.json({ items: [] }),
      Response.json({ html_url: "https://github.com/example/catalog/issues/1", number: 1 })]);
    assert.equal(r.response.status, 200);
    assert.equal(r.body.existing, false);
    assert.equal(r.calls.length, 4);
  });
  await t.test("archived repositories remain ineligible", async () => {
    const r = await run(valid, [verified(), Response.json({ private: false, archived: true })]);
    assert.equal(r.response.status, 422);
    assert.equal(r.calls.length, 2);
  });
  await t.test("an existing issue is returned without creation", async () => {
    const r = await run(valid, [verified(), publicRepo(), Response.json({ items: [
      { html_url: "https://github.com/example/catalog/issues/1", number: 1 },
    ] })]);
    assert.equal(r.response.status, 200);
    assert.equal(r.body.existing, true);
    assert.equal(r.calls.length, 3);
  });
  await t.test("unavailable duplicate search cannot create an issue", async () => {
    for (const status of [429, 503]) {
      const r = await run(valid, [verified(), publicRepo(), Response.json({}, { status }),
        Response.json({ html_url: "https://github.com/example/catalog/issues/2", number: 2 })]);
      assert.equal(r.response.status, 502);
      assert.equal(r.calls.length, 3);
    }
  });
  await t.test("malformed or incomplete duplicate search cannot create an issue", async () => {
    for (const found of [null, {}, { items: null }, { items: {} }, { items: [null] },
      { items: [{}] }, { items: [{ number: 0, html_url: "" }] },
      { items: [], incomplete_results: true }]) {
      const r = await run(valid, [verified(), publicRepo(), Response.json(found),
        Response.json({ html_url: "https://github.com/example/catalog/issues/2", number: 2 })]);
      assert.equal(r.response.status, 502);
      assert.equal(r.calls.length, 3);
    }
  });
});
