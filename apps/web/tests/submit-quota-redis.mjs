// Explicit integration check: node --test tests/submit-quota-redis.mjs
// Requires redis-server and redis-cli. No external services, TCP listener or live credentials.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn, execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { takeSubmissionSlot } from '../lib/submit-quota.ts';

const exec = promisify(execFile);
test('real Redis enforces the submission quota across concurrent route instances', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'submit-quota-'));
  const socket = join(dir, 'redis.sock');
  const server = spawn('redis-server', ['--port', '0', '--unixsocket', socket, '--unixsocketperm', '700',
    '--save', '', '--appendonly', 'no', '--dir', dir], { stdio: 'ignore' });
  const exited = new Promise(resolve => { server.once('exit', resolve); server.once('error', resolve); });
  const realFetch = globalThis.fetch;
  const names = ['SUBMIT_GITHUB_TOKEN', 'TURNSTILE_SECRET_KEY', 'TURNSTILE_EXPECTED_HOSTNAME', 'KV_REST_API_URL', 'KV_REST_API_TOKEN'];
  const old = names.map(name => process.env[name]);
  const originalNow = Date.now;
  t.after(async () => {
    globalThis.fetch = realFetch; Date.now = originalNow;
    names.forEach((name, i) => { if (old[i] === undefined) delete process.env[name]; else process.env[name] = old[i]; });
    server.kill('SIGTERM'); await exited; await rm(dir, { recursive: true, force: true });
  });
  const command = async (...args) => JSON.parse((await exec('redis-cli', ['-s', socket, '--json', ...args.map(String)], { timeout: 5000 })).stdout);
  let ready = false;
  for (let i = 0; i < 100; i++) {
    try { if (await command('PING') === 'PONG') { ready = true; break; } } catch { /* starting */ }
    await delay(20);
  }
  assert.ok(ready, 'disposable Redis must start; absence is a failure, not a skipped acceptance check');
  let key;
  let downstream = 0;
  globalThis.fetch = async (input, init) => {
    if (String(input) === 'https://quota.example/') {
      const args = JSON.parse(String(init.body)); key = args[3];
      return Response.json({ result: await command(...args) });
    }
    downstream++;
    if (String(input).includes('siteverify')) return Response.json({ success: true, hostname: 'esp-atlas.com', action: 'submit' });
    if (String(input).includes('search/issues')) return Response.json({ items: [{ number: 1, html_url: 'https://github.com/example/catalog/issues/1' }] });
    if (String(input) === 'https://api.github.com/repos/example/firmware') return Response.json({ private: false });
    throw Error('unexpected endpoint: no network fallback');
  };
  Object.assign(process.env, { SUBMIT_GITHUB_TOKEN: 'synthetic', TURNSTILE_SECRET_KEY: 'synthetic',
    KV_REST_API_URL: 'https://quota.example', KV_REST_API_TOKEN: 'synthetic' });
  delete process.env.TURNSTILE_EXPECTED_HOSTNAME;
  const handlers = await Promise.all([1, 2].map(async n => (await import(new URL(`../app/api/submit/route.ts?redis-instance=${n}`, import.meta.url).href)).POST));
  const request = () => new Request('http://localhost/api/submit', { method: 'POST',
    headers: { 'x-forwarded-for': '192.0.2.21' }, body: JSON.stringify({ repo: 'https://github.com/example/firmware', turnstile: 'synthetic' }) });
  await t.test('20 simultaneous attempts admit exactly five across two instances', async () => {
    const responses = await Promise.all(Array.from({ length: 20 }, (_, n) => handlers[n % 2](request())));
    assert.equal(responses.filter(r => r.status === 200).length, 5);
    assert.equal(responses.filter(r => r.status === 429).length, 15);
    assert.equal(downstream, 15);
    assert.equal(await command('ZCARD', key), 5);
    const ttl = await command('PTTL', key);
    assert.ok(ttl > 3_590_000 && ttl <= 3_600_000);
    assert.match(key, /^submit:quota:v1:[0-9a-f]{64}$/);
  });
  await t.test('a fresh instance and a skewed application clock cannot reset the quota', async () => {
    Date.now = () => originalNow() + 86_400_000;
    try {
      const post = (await import(new URL('../app/api/submit/route.ts?redis-instance=fresh', import.meta.url).href)).POST;
      assert.equal((await post(request())).status, 429);
    } finally { Date.now = originalNow; }
    assert.equal(downstream, 15);
  });
  await t.test('the rolling window prunes expired entries and preserves recent attempts', async () => {
    const times = await command('TIME');
    const now = Number(times[0]) * 1000 + Math.floor(Number(times[1]) / 1000);
    const members = await command('ZRANGE', key, 0, -1);
    await command('ZADD', key, now - 3_600_001, members[0]);
    assert.equal((await handlers[0](request())).status, 200);
    assert.equal((await handlers[1](request())).status, 429);
    assert.equal(await command('ZCARD', key), 5);
    assert.equal(await command('ZSCORE', key, members[0]), null);
  });
  await t.test('another address has an independent quota', async () => {
    assert.deepEqual(await takeSubmissionSlot('192.0.2.22', 'synthetic', { url: process.env.KV_REST_API_URL, token: 'synthetic' }), { status: 'allowed' });
    assert.equal(await command('DBSIZE'), 2);
  });
  await t.test('a database refusal cannot fall back to a new in-memory allowance', async () => {
    server.kill('SIGTERM'); await exited;
    downstream = 0;
    assert.equal((await handlers[0](request())).status, 503);
    assert.equal(downstream, 0);
  });
});
