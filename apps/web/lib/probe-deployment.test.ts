import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";
import { probe, PATHS, TRIES, DELAY_MS, baseUrl } from "../scripts/probe-deployment.mjs";

// The promotion gate's probe (2026-12-04 outage: a build whose every /api route answered 500 went live). A deployment
// is promotable only when each path answers 200 within TRIES attempts; a redirect (the SSO wall when the bypass is
// wrong) or a hang is a failure, never a pass.
type Handler = (req: IncomingMessage, res: ServerResponse, hit: number) => void;

async function serve(handler: Handler): Promise<{ url: string; hits: Map<string, number>; headers: string[]; close: () => Promise<void> }> {
  const hits = new Map<string, number>();
  const headers: string[] = [];
  const server = createServer((req, res) => {
    const n = (hits.get(req.url ?? "") ?? 0) + 1;
    hits.set(req.url ?? "", n);
    headers.push(String(req.headers["x-vercel-protection-bypass"] ?? ""));
    handler(req, res, n);
  });
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  const { port } = server.address() as AddressInfo;
  return {
    url: `http://127.0.0.1:${port}`, hits, headers,
    close: () => new Promise<void>((r) => { server.closeAllConnections(); server.close(() => r()); }),
  };
}
const fast = { tries: 3, delayMs: 5, timeoutMs: 200 };

test("the committed gate: three API paths, three tries, ten seconds apart", () => {
  assert.deepEqual(PATHS, ["/api/health", "/api/status", "/api/parts?limit=1"]);
  assert.equal(TRIES, 3);
  assert.equal(DELAY_MS, 10_000);
});

test("three 200s pass, each on its first attempt, with the bypass header on every request", async () => {
  const s = await serve((_q, res) => { res.writeHead(200).end("{}"); });
  try {
    const r = await probe({ base: s.url, secret: "s3cret", ...fast });
    assert.equal(r.ok, true);
    assert.deepEqual(r.results.map((x: { path: string; status: number; attempts: number }) => [x.path, x.status, x.attempts]),
      [["/api/health", 200, 1], ["/api/status", 200, 1], ["/api/parts?limit=1", 200, 1]]);
    assert.deepEqual(s.headers, ["s3cret", "s3cret", "s3cret"]);
  } finally { await s.close(); }
});

test("a path that keeps answering 500 fails after exactly three attempts", async () => {
  const s = await serve((q, res) => { res.writeHead(q.url === "/api/status" ? 500 : 200).end("x"); });
  try {
    const r = await probe({ base: s.url, secret: "k", ...fast });
    assert.equal(r.ok, false);
    assert.equal(s.hits.get("/api/status"), 3);
    assert.deepEqual(r.results.find((x: { path: string }) => x.path === "/api/status"), { path: "/api/status", status: 500, attempts: 3 });
  } finally { await s.close(); }
});

test("a cold start that answers 503 once and then 200 passes on the second attempt", async () => {
  const s = await serve((_q, res, n) => { res.writeHead(n === 1 ? 503 : 200).end("x"); });
  try {
    const r = await probe({ base: s.url, secret: "k", ...fast });
    assert.equal(r.ok, true);
    assert.ok(r.results.every((x: { attempts: number }) => x.attempts === 2));
  } finally { await s.close(); }
});

test("a redirect (the protection wall) is a failure and is never followed", async () => {
  const s = await serve((q, res) => {
    if (q.url === "/login") { res.writeHead(200).end("sso"); return; }
    res.writeHead(302, { location: "/login" }).end();
  });
  try {
    const r = await probe({ base: s.url, secret: "wrong", ...fast });
    assert.equal(r.ok, false);
    assert.equal(s.hits.get("/login"), undefined);
    assert.ok(r.results.every((x: { status: number }) => x.status === 302));
  } finally { await s.close(); }
});

test("a request that hangs past the timeout is a failed attempt, not a stuck job", async () => {
  const s = await serve((q, res) => { if (q.url !== "/api/health") res.writeHead(200).end("x"); });
  try {
    const t0 = Date.now();
    const r = await probe({ base: s.url, secret: "k", ...fast });
    assert.equal(r.ok, false);
    assert.equal(r.results[0].status, 0);
    assert.equal(r.results[0].attempts, 3);
    assert.ok(Date.now() - t0 < 5_000);
  } finally { await s.close(); }
});

test("the deployment URL from Vercel's event may come without a scheme", () => {
  assert.equal(baseUrl("esp-atlas-abc123-flowcoders.vercel.app"), "https://esp-atlas-abc123-flowcoders.vercel.app");
  assert.equal(baseUrl("https://esp-atlas-abc123-flowcoders.vercel.app/"), "https://esp-atlas-abc123-flowcoders.vercel.app");
  assert.throws(() => baseUrl(""), /deployment url/);
});
