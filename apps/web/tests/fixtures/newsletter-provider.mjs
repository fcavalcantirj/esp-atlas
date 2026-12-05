// Fakes for the newsletter's unit tests (createFakeResend().fetch) and the Playwright suite (run as a server on
// 127.0.0.1:8767). Synthetic and in memory. SPEC-monetization.md §4: the Resend key is send-only, so the fake Resend
// answers only POST /emails and POST /emails/batch (with Idempotency-Key), shaped after Resend's published docs
// (read 2026-12-01). Under /kv sits a fake Upstash Redis REST API (a JSON command array in the body, {"result"} or
// {"error"}, per Upstash's REST docs) with the few commands the subscriber store uses. GET /__state is test-only.
import { createServer } from "node:http";

export const FAKE_KEY = "re_test_key";
export const FAKE_KV_TOKEN = "kv_test_token";

export function createFakeResend() {
  const state = /** @type {any} */ ({ emails: [], batches: [], strings: {}, sets: {}, ttl: {}, idempotency: {}, seq: 0 });
  const id = (p) => `${p}_${++state.seq}`;
  const missing = (m) => !m || !m.from || !m.subject || !Array.isArray(m.to) || m.to.length === 0;

  function kv(args) {
    const [cmd, ...a] = args.map(String);
    const set = (k) => (state.sets[k] ??= []);
    switch ((cmd || "").toUpperCase()) {
      case "SET": {
        const [k, v, ...opts] = a;
        const nx = opts.some((o) => o.toUpperCase() === "NX");
        if (nx && k in state.strings) return null;
        state.strings[k] = v;
        const ex = opts.findIndex((o) => o.toUpperCase() === "EX");
        if (ex >= 0) state.ttl[k] = Number(opts[ex + 1]);
        return "OK";
      }
      case "GET": return a[0] in state.strings ? state.strings[a[0]] : null;
      case "MGET": return a.map((k) => (k in state.strings ? state.strings[k] : null));
      case "DEL": {
        let n = 0;
        for (const k of a) {
          if (k in state.strings) { delete state.strings[k]; n++; }
          if (k in state.sets) { delete state.sets[k]; n++; }
        }
        return n;
      }
      case "SADD": { const s = set(a[0]); let n = 0; for (const m of a.slice(1)) if (!s.includes(m)) { s.push(m); n++; } return n; }
      case "SREM": {
        const s = state.sets[a[0]] ?? [];
        const keep = s.filter((m) => !a.slice(1).includes(m));
        const n = s.length - keep.length;
        if (keep.length) state.sets[a[0]] = keep; else delete state.sets[a[0]];
        return n;
      }
      case "SMEMBERS": return [...(state.sets[a[0]] ?? [])];
      case "SCARD": return (state.sets[a[0]] ?? []).length;
      case "SCAN": {
        // SCAN cursor [MATCH pattern] [COUNT n]: Redis treats COUNT as a hint, so this fake answers in pages of at most
        // 2 keys whatever COUNT says; a caller must follow the cursor until it comes back "0".
        const at = Number(a[0]);
        const m = a.findIndex((o) => o.toUpperCase() === "MATCH");
        const glob = m >= 0 ? new RegExp(`^${a[m + 1].replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".")}$`) : /.*/;
        const keys = [...Object.keys(state.strings), ...Object.keys(state.sets)].sort();
        const page = keys.slice(at, at + 2);
        const next = at + 2 >= keys.length ? "0" : String(at + 2);
        return [next, page.filter((k) => glob.test(k))];
      }
      default: throw new Error(`ERR unknown command '${cmd}'`);
    }
  }

  function handle(method, rawPath, body, auth, headers = {}) {
    const url = new URL(rawPath, "http://fake");
    const p = url.pathname;
    if (p === "/__state") return [200, state];
    if (p === "/kv" || p === "/kv/") {
      if (auth !== `Bearer ${FAKE_KV_TOKEN}`) return [401, { error: "WRONGPASS invalid password" }];
      if (method !== "POST" || !Array.isArray(body)) return [400, { error: "ERR invalid command" }];
      try {
        return [200, { result: kv(body) }];
      } catch (e) {
        return [400, { error: String(e.message) }];
      }
    }
    if (auth !== `Bearer ${FAKE_KEY}`) {
      return [401, { statusCode: 401, message: "Missing API Key", name: "missing_api_key" }];
    }
    if (p === "/emails" && method === "POST") {
      // Resend keeps an Idempotency-Key 24 h: the same key and body replay the first reply (nothing sent); the same key
      // with another body is 409 invalid_idempotent_request.
      const key = headers["idempotency-key"];
      const seen = key ? state.idempotency[key] : undefined;
      if (seen) {
        return seen.body === JSON.stringify(body) ? seen.reply
          : [409, { statusCode: 409, message: "same idempotency key, different payload", name: "invalid_idempotent_request" }];
      }
      if (missing(body)) return [422, { statusCode: 422, message: "missing field", name: "validation_error" }];
      const reply = [200, { id: id("email") }];
      state.emails.push(body);
      if (key) state.idempotency[key] = { body: JSON.stringify(body), reply };
      return reply;
    }
    if (p === "/emails/batch" && method === "POST") {
      const key = headers["idempotency-key"];
      if (key && state.idempotency[key]) return state.idempotency[key];
      if (!Array.isArray(body) || body.length === 0 || body.length > 100 || body.some(missing)) {
        return [422, { statusCode: 422, message: "invalid batch", name: "validation_error" }];
      }
      const reply = [200, { data: body.map(() => ({ id: id("email") })) }];
      state.emails.push(...body);
      state.batches.push({ key: key ?? null, size: body.length });
      if (key) state.idempotency[key] = reply;
      return reply;
    }
    return [404, { statusCode: 404, message: `no route ${method} ${p}`, name: "not_found" }];
  }

  /** A fetch() over the fakes, for unit tests. */
  async function fakeFetch(input, init = {}) {
    const url = new URL(typeof input === "string" ? input : input.url);
    const headers = new Headers(init.headers ?? {});
    const body = init.body ? JSON.parse(init.body) : {};
    const lower = Object.fromEntries([...headers.entries()].map(([k, v]) => [k.toLowerCase(), v]));
    const [status, payload] = handle(init.method ?? "GET", url.pathname + url.search, body, headers.get("authorization"), lower);
    return new Response(JSON.stringify(payload), { status, headers: { "content-type": "application/json" } });
  }

  return { state, handle, fetch: fakeFetch };
}

// As a server for the Playwright suite: `node tests/fixtures/newsletter-provider.mjs`
if (import.meta.url === `file://${process.argv[1]}`) {
  const fake = createFakeResend();
  createServer((req, res) => {
    let raw = "";
    req.on("data", (c) => { raw += c; });
    req.on("end", () => {
      let body = {};
      try { body = raw ? JSON.parse(raw) : {}; } catch { body = {}; }
      const [status, payload] = fake.handle(req.method, req.url, body, req.headers.authorization, req.headers);
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(payload));
    });
  }).listen(8767, "127.0.0.1");
}
