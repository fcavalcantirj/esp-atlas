import { test } from "node:test";
import assert from "node:assert/strict";
import { POST } from "../app/api/submit/route.ts";

test("submission route enforces its input and upstream boundary", async (t) => {
  const names = ["SUBMIT_GITHUB_TOKEN", "TURNSTILE_SECRET_KEY", "TURNSTILE_EXPECTED_HOSTNAME", "KV_REST_API_URL", "KV_REST_API_TOKEN"];
  const old = names.map((name) => process.env[name]);
  const realFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = realFetch;
    names.forEach((name, i) => {
      if (old[i] === undefined) delete process.env[name];
      else process.env[name] = old[i];
    });
  });
  process.env.SUBMIT_GITHUB_TOKEN = "synthetic-test-only";
  process.env.TURNSTILE_SECRET_KEY = "synthetic-test-only";
  delete process.env.TURNSTILE_EXPECTED_HOSTNAME;
  process.env.KV_REST_API_URL = "https://quota.example";
  process.env.KV_REST_API_TOKEN = "synthetic-store-token";
  let serial = 0;
  const valid = { repo: "https://github.com/example/firmware", turnstile: "test-token" };

  async function run(body: unknown, replies: (Response | Error)[], headers: Record<string, string> = {}) {
    const calls: string[] = [];
    globalThis.fetch = async (url) => {
      if (String(url) === "https://quota.example/") return Response.json({ result: [1, 0] });
      calls.push(String(url));
      const next = replies.shift();
      assert.ok(next, "unexpected outbound request");
      if (next instanceof Error) throw next;
      return next;
    };
    const response = await POST(new Request("http://localhost/api/submit", {
      method: "POST", headers: { "content-type": "application/json", "x-forwarded-for": `192.0.2.${++serial}`, ...headers },
      body: JSON.stringify(body),
    }));
    return { response, calls, body: await response.json() };
  }
  const verification = { success: true, hostname: "esp-atlas.com", action: "submit" };
  const verified = () => Response.json(verification);
  const publicRepo = () => Response.json({ private: false, archived: false, full_name: "example/firmware" });
  const creationReplies = (result: unknown) => [Response.json(result), publicRepo(), Response.json({ items: [] }),
    Response.json({ html_url: "https://github.com/example/catalog/issues/1", number: 1 })];

  await t.test("wrong challenge hostname never reaches GitHub", async () => {
    for (const hostname of ["unexpected.example", "esp-atlas.com.unexpected.example", "", null, ["esp-atlas.com"]]) {
      const r = await run(valid, creationReplies({ ...verification, hostname }));
      assert.equal(r.response.status, 403);
      assert.equal(r.calls.length, 1);
    }
  });
  await t.test("wrong challenge action never reaches GitHub", async () => {
    for (const action of ["newsletter", "Submit", "", null, ["submit"]]) {
      const r = await run(valid, creationReplies({ ...verification, action }));
      assert.equal(r.response.status, 403);
      assert.equal(r.calls.length, 1);
    }
  });
  await t.test("missing challenge context never reaches GitHub", async () => {
    for (const result of [{ success: true }, { success: true, hostname: "esp-atlas.com" }, { success: true, action: "submit" }]) {
      const r = await run(valid, creationReplies(result));
      assert.equal(r.response.status, 403);
      assert.equal(r.calls.length, 1);
    }
  });
  await t.test("malformed verification objects fail closed", async () => {
    for (const result of [null, [], true, "success", { ...verification, success: "true" }]) {
      const r = await run(valid, creationReplies(result));
      assert.equal(r.response.status, 403);
      assert.equal(r.calls.length, 1);
    }
  });
  await t.test("request headers and payload cannot choose challenge context", async () => {
    const r = await run({ ...valid, hostname: "unexpected.example", action: "newsletter" },
      creationReplies({ success: true, hostname: "unexpected.example", action: "newsletter" }),
      { host: "unexpected.example", "x-forwarded-host": "unexpected.example", origin: "https://unexpected.example" });
    assert.equal(r.response.status, 403);
    assert.equal(r.calls.length, 1);
  });
  await t.test("configured deployment hostname replaces the default", async () => {
    process.env.TURNSTILE_EXPECTED_HOSTNAME = " Preview.Example ";
    try {
      const accepted = await run(valid, creationReplies({ ...verification, hostname: "preview.example" }));
      assert.equal(accepted.response.status, 200);
      assert.equal(accepted.calls.length, 4);
      const rejected = await run(valid, creationReplies(verification));
      assert.equal(rejected.response.status, 403);
      assert.equal(rejected.calls.length, 1);
    } finally {
      delete process.env.TURNSTILE_EXPECTED_HOSTNAME;
    }
  });
  await t.test("empty hostname configuration fails before fetch", async () => {
    process.env.TURNSTILE_EXPECTED_HOSTNAME = " ";
    try {
      const r = await run(valid, creationReplies(verification));
      assert.equal(r.response.status, 503);
      assert.equal(r.calls.length, 0);
    } finally {
      delete process.env.TURNSTILE_EXPECTED_HOSTNAME;
    }
  });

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

test("submission quota is shared and unavailable storage fails closed", async (t) => {
  const names = ["SUBMIT_GITHUB_TOKEN", "TURNSTILE_SECRET_KEY", "TURNSTILE_EXPECTED_HOSTNAME", "KV_REST_API_URL", "KV_REST_API_TOKEN"];
  const old = names.map(name => process.env[name]);
  const realFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = realFetch;
    names.forEach((name, i) => {
      if (old[i] === undefined) delete process.env[name]; else process.env[name] = old[i];
    });
  });
  process.env.SUBMIT_GITHUB_TOKEN = "synthetic-test-only";
  process.env.TURNSTILE_SECRET_KEY = "synthetic-test-only";
  process.env.KV_REST_API_URL = "https://quota.example";
  process.env.KV_REST_API_TOKEN = "synthetic-store-token";
  delete process.env.TURNSTILE_EXPECTED_HOSTNAME;
  const second = (await import(new URL("../app/api/submit/route.ts?quota-instance=2", import.meta.url).href)).POST;
  const request = (ip: string) => new Request("https://esp-atlas.com/api/submit", {
    method: "POST", headers: { "x-forwarded-for": ip },
    body: JSON.stringify({ repo: "https://github.com/example/firmware", turnstile: "synthetic" }),
  });
  let slots = 0;
  let downstream = 0;
  let storeReply = () => Response.json({ result: ++slots <= 5 ? [1, 0] : [0, 2000] });
  globalThis.fetch = async (url) => {
    if (String(url) === "https://quota.example/") return storeReply();
    downstream++;
    if (String(url).includes("siteverify")) return Response.json({ success: true, hostname: "esp-atlas.com", action: "submit" });
    if (String(url).includes("search/issues")) return Response.json({ items: [{ number: 1, html_url: "https://github.com/example/catalog/issues/1" }] });
    return Response.json({ private: false });
  };
  await t.test("independent instances share five admissions", async () => {
    const responses: Response[] = [];
    for (let i = 0; i < 8; i++) responses.push(await [POST, second][i % 2](request("198.51.100.201")));
    assert.deepEqual(responses.map(r => r.status), [200, 200, 200, 200, 200, 429, 429, 429]);
    assert.equal(responses[5].headers.get("retry-after"), "2");
    assert.equal(downstream, 15);
  });
  await t.test("store failure stops before challenge verification", async () => {
    downstream = 0;
    storeReply = () => Response.json({ error: "synthetic private diagnostic" }, { status: 503 });
    const response = await POST(request("198.51.100.202"));
    assert.equal(response.status, 503);
    assert.equal(downstream, 0);
    assert.equal((await response.text()).includes("diagnostic"), false);
  });
});
