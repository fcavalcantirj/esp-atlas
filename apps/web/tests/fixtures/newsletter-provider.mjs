// A fake Resend API (SPEC-monetization.md §4) for the newsletter's unit tests (createFakeResend().fetch) and the
// Playwright suite (run as a server on 127.0.0.1:8767). Synthetic, in memory, shaped after Resend's published OpenAPI
// (https://resend.com/openapi.json, read 2026-11-30): lists are {object:"list", has_more, data} with `limit`/`after`,
// contacts are addressed by id or email. GET /__state is test-only. A topic named in `refuseTopics` is refused (422),
// standing in for an unpublished Free-plan Topic limit.
import { createServer } from "node:http";

export const FAKE_KEY = "re_test_key";
const PAGE = 2; // small pages so pagination is exercised

export function createFakeResend({ refuseTopics = ["board:fixture-board-lonely"] } = {}) {
  const state = /** @type {any} */ ({ segments: [], topics: [], contacts: [], emails: [], broadcasts: [], seq: 0 });
  const id = (p) => `${p}_${++state.seq}`;
  const list = (items, url) => {
    const after = url.searchParams.get("after");
    const start = after ? items.findIndex((x) => x.id === after) + 1 : 0;
    const data = items.slice(start, start + PAGE);
    return [200, { object: "list", has_more: start + PAGE < items.length, data }];
  };
  const contact = (key) => state.contacts.find((c) => c.id === key || c.email === decodeURIComponent(key));

  function handle(method, rawPath, body, auth) {
    const url = new URL(rawPath, "http://fake");
    const p = url.pathname;
    if (p === "/__state") return [200, state];
    if (auth !== `Bearer ${FAKE_KEY}`) return [401, { message: "missing or invalid API key" }];
    let m;
    if (p === "/segments" && method === "GET") return list(state.segments, url);
    if (p === "/segments" && method === "POST") {
      const s = { id: id("seg"), name: body.name };
      state.segments.push(s);
      return [200, { object: "segment", id: s.id }];
    }
    if (p === "/topics" && method === "GET") return list(state.topics, url);
    if (p === "/topics" && method === "POST") {
      if (refuseTopics.includes(body.name)) return [422, { message: "topic limit reached" }];
      const t = { id: id("topic"), name: body.name, default_subscription: body.default_subscription };
      state.topics.push(t);
      return [200, { object: "topic", id: t.id }];
    }
    if (p === "/contacts" && method === "POST") {
      if (contact(body.email)) return [409, { message: "contact already exists" }];
      const c = { id: id("contact"), email: body.email, unsubscribed: Boolean(body.unsubscribed),
                  segments: [...(body.segments ?? [])], topics: [...(body.topics ?? [])] };
      state.contacts.push(c);
      return [200, { object: "contact", id: c.id }];
    }
    if ((m = /^\/contacts\/([^/]+)$/.exec(p))) {
      const c = contact(m[1]);
      if (!c) return [404, { message: "contact not found" }];
      if (method === "GET") return [200, { object: "contact", ...c }];
      if (method === "PATCH") { if ("unsubscribed" in body) c.unsubscribed = Boolean(body.unsubscribed); return [200, { id: c.id }]; }
    }
    if ((m = /^\/contacts\/([^/]+)\/segments\/([^/]+)$/.exec(p)) && method === "POST") {
      const c = contact(m[1]);
      if (!c) return [404, { message: "contact not found" }];
      if (!c.segments.includes(m[2])) c.segments.push(m[2]);
      return [200, { id: m[2] }];
    }
    if ((m = /^\/contacts\/([^/]+)\/topics$/.exec(p)) && method === "PATCH") {
      const c = contact(m[1]);
      if (!c) return [404, { message: "contact not found" }];
      for (const t of body.topics ?? []) {
        c.topics = c.topics.filter((x) => x.id !== t.id).concat([t]);
      }
      return [200, { id: c.id }];
    }
    if (p === "/emails" && method === "POST") {
      state.emails.push(body);
      return [200, { id: id("email") }];
    }
    // Broadcasts: a draft (send false) can be sent once or deleted; anything else is refused, as Resend documents
    // ("Remove an existing broadcast that is in the draft status"). Listed oldest first with their status and time.
    if (p === "/broadcasts" && method === "GET") return list(state.broadcasts, url);
    if (p === "/broadcasts" && method === "POST") {
      if (!body.segment_id || !body.from || !body.subject) return [422, { message: "missing required field" }];
      const b = { ...body, id: id("broadcast"), status: body.send ? "queued" : "draft",
                  created_at: new Date(Date.UTC(2026, 10, 30, 12, 0, 0, state.seq)).toISOString() };
      delete b.send;
      state.broadcasts.push(b);
      return [200, { id: b.id }];
    }
    if ((m = /^\/broadcasts\/([^/]+)\/send$/.exec(p)) && method === "POST") {
      const b = state.broadcasts.find((x) => x.id === m[1]);
      if (!b) return [404, { message: "broadcast not found" }];
      if (b.status !== "draft") return [422, { message: "broadcast already sent" }];
      b.status = "queued";
      return [200, { id: b.id }];
    }
    if ((m = /^\/broadcasts\/([^/]+)$/.exec(p)) && method === "DELETE") {
      const i = state.broadcasts.findIndex((x) => x.id === m[1]);
      if (i < 0) return [404, { message: "broadcast not found" }];
      if (state.broadcasts[i].status !== "draft") return [422, { message: "only drafts can be removed" }];
      state.broadcasts.splice(i, 1);
      return [200, { id: m[1], deleted: true }];
    }
    return [404, { message: `no route ${method} ${p}` }];
  }

  /** A fetch() over the fake, for unit tests. */
  async function fakeFetch(input, init = {}) {
    const url = new URL(typeof input === "string" ? input : input.url);
    const headers = new Headers(init.headers ?? {});
    const body = init.body ? JSON.parse(init.body) : {};
    const [status, payload] = handle(init.method ?? "GET", url.pathname + url.search, body, headers.get("authorization"));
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
      const [status, payload] = fake.handle(req.method, req.url, body, req.headers.authorization);
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(payload));
    });
  }).listen(8767, "127.0.0.1");
}
