import test from "node:test";
import assert from "node:assert/strict";
import { POST as issuePOST } from "../app/api/form-grant/route.ts";
import { POST as signupPOST } from "../app/api/newsletter/route.ts";
import { signBoard } from "./newsletter/token.ts";

const names = ["RESEND_API_KEY","NEWSLETTER_SIGNING_SECRET","NEWSLETTER_FROM","NEWSLETTER_SITE_URL","RESEND_API_BASE",
  "KV_REST_API_URL","KV_REST_API_TOKEN","VERCEL_ENV","BROWTUX_ENDPOINT","BROWTUX_SITE","BROWTUX_KEY","BROWTUX_VERCEL_BYPASS"];
const SECRET = "newsletter-test-secret-0123456789";
const BOARD = { id: "m5stick-s3", name: "M5StickS3" };
const OTHER = { id: "xiao-esp32s3", name: "XIAO ESP32S3" };

test("esp-atlas form grants preserve legitimate, refresh, double-click, binding and fresh-token limits", async (t) => {
  const old = Object.fromEntries(names.map((n) => [n, process.env[n]])); const realFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = realFetch; for (const n of names) old[n] === undefined ? delete process.env[n] : process.env[n] = old[n]; });
  Object.assign(process.env, { RESEND_API_KEY:"re_test", NEWSLETTER_SIGNING_SECRET:SECRET, NEWSLETTER_FROM:"news@example.test",
    NEWSLETTER_SITE_URL:"https://esp-atlas.test", RESEND_API_BASE:"https://resend.test", KV_REST_API_URL:"https://kv.test",
    KV_REST_API_TOKEN:"kv_test", VERCEL_ENV:"production", BROWTUX_ENDPOINT:"https://guard.test/api/check",
    BROWTUX_SITE:"esp_atlas_test", BROWTUX_KEY:"k".repeat(32), BROWTUX_VERCEL_BYPASS:"bypass" });
  const issued = new Map<string,string>(); const used = new Set<string>(); let serial=0, accepted=0, emails=0, forceExpired=false;
  const guardBodies: Record<string,unknown>[] = [];
  globalThis.fetch = async (input, init={}) => {
    const url=String(input); const body=init.body ? JSON.parse(String(init.body)) : {};
    if(url==="https://guard.test/api/check"){
      guardBodies.push(body);
      if(!body.operation){return Response.json({mode:"observe",action:"allow",would_block:false,status:200,reasons:[],stats:{requests:1,distinct_paths:1}});}
      if(body.operation==="issue"){const token=`v1.current.${String(++serial).padStart(86,"a")}.${"b".repeat(43)}`;issued.set(token,body.context);return Response.json({status:"issued",token,expires_at:2_100_000_000},{status:201});}
      if(forceExpired)return Response.json({status:"expired"},{status:410});
      if(issued.get(body.token)!==body.context)return Response.json({status:"invalid"},{status:400});
      if(used.has(body.token))return Response.json({status:"replayed"},{status:409}); used.add(body.token);
      if(accepted>=2)return Response.json({status:"limited",retry_after:60},{status:429}); accepted++; return Response.json({status:"accepted"});
    }
    if(url==="https://resend.test/emails"){emails++;return Response.json({id:`mail-${emails}`});}
    throw new Error(`unexpected external call ${url}`);
  };
  const board = (v=BOARD) => ({ ...v, sig: signBoard(v, SECRET) });
  const issue = async (v=BOARD) => { const b=board(v); const r=await issuePOST(new Request("https://esp-atlas.test/api/form-grant",{method:"POST",headers:{"content-type":"application/json","x-real-ip":"198.51.100.2",origin:"https://esp-atlas.test"},body:JSON.stringify({action:"newsletter_signup",board:b.id,board_name:b.name,board_sig:b.sig})}));return {r,body:await r.json() as {grant:string},board:b}; };
  const signup = async (grant:string,b=board()) => signupPOST(new Request("https://esp-atlas.test/api/newsletter",{method:"POST",headers:{"content-type":"application/json","x-real-ip":"198.51.100.2"},body:JSON.stringify({email:"person@example.test",consent:true,website:"",board:b.id,board_name:b.name,board_sig:b.sig,grant})}));

  const first=await issue(); assert.equal(first.r.status,201); assert.equal((await signup(first.body.grant,first.board)).status,202); assert.equal(emails,1);
  assert.equal((await signup(first.body.grant,first.board)).status,409,"double-click/back-button replay"); assert.equal(emails,1);
  const cross=await issue(); assert.equal((await signup(cross.body.grant,board(OTHER))).status,400,"cross-context token"); assert.equal(emails,1);
  forceExpired=true; const stale=await issue(); assert.equal((await signup(stale.body.grant,stale.board)).status,410); forceExpired=false;
  const refreshed=await issue(); assert.equal((await signup(refreshed.body.grant,refreshed.board)).status,202,"expired form refresh"); assert.equal(emails,2);
  const over=await issue(); const limited=await signup(over.body.grant,over.board); assert.equal(limited.status,429,"fresh grants cannot bypass action work budget"); assert.equal(emails,2);
  const serialized=JSON.stringify(guardBodies); assert.doesNotMatch(serialized,/person@example\.test/); assert.doesNotMatch(serialized,/198\.51\.100\.2/);
});

test("form grant origin is supplemental and cross-site signals are rejected", async (t) => {
  const old=Object.fromEntries(names.map(n=>[n,process.env[n]])); const realFetch = globalThis.fetch;
  t.after(()=>{ globalThis.fetch = realFetch; for(const n of names)old[n]===undefined?delete process.env[n]:process.env[n]=old[n]; });
  globalThis.fetch = async () => Response.json({mode:"observe",action:"allow",would_block:false,status:200,reasons:[],stats:{requests:1,distinct_paths:1}});
  Object.assign(process.env,{RESEND_API_KEY:"re_test",NEWSLETTER_SIGNING_SECRET:SECRET,NEWSLETTER_FROM:"news@example.test",NEWSLETTER_SITE_URL:"https://esp-atlas.test",KV_REST_API_URL:"https://kv.test",KV_REST_API_TOKEN:"kv",VERCEL_ENV:"production",BROWTUX_ENDPOINT:"https://guard.test/api/check",BROWTUX_SITE:"esp_atlas_test",BROWTUX_KEY:"k".repeat(32)});
  const b={...BOARD,sig:signBoard(BOARD,SECRET)};const r=await issuePOST(new Request("https://esp-atlas.test/api/form-grant",{method:"POST",headers:{"content-type":"application/json",origin:"https://evil.test","x-real-ip":"198.51.100.2"},body:JSON.stringify({action:"newsletter_signup",board:b.id,board_name:b.name,board_sig:b.sig})}));assert.equal(r.status,403);
});

test("newsletter grant failures (missing grant, timeout, outage, bad response) never authorize Resend and recover cleanly", async (t) => {
  const old = Object.fromEntries(names.map((n) => [n, process.env[n]]));
  const realFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = realFetch;
    for (const n of names) old[n] === undefined ? delete process.env[n] : (process.env[n] = old[n]);
  });
  Object.assign(process.env, {
    RESEND_API_KEY: "re_test",
    NEWSLETTER_SIGNING_SECRET: SECRET,
    NEWSLETTER_FROM: "news@example.test",
    NEWSLETTER_SITE_URL: "https://esp-atlas.test",
    RESEND_API_BASE: "https://resend.test",
    KV_REST_API_URL: "https://kv.test",
    KV_REST_API_TOKEN: "kv_test",
    VERCEL_ENV: "production",
    BROWTUX_ENDPOINT: "https://guard.test/api/check",
    BROWTUX_SITE: "esp_atlas_test",
    BROWTUX_KEY: "k".repeat(32),
    BROWTUX_MODE: "observe",
  });
  const b = { ...BOARD, sig: signBoard(BOARD, SECRET) };
  let emails = 0;
  let phase: "timeout" | "store_503" | "malformed" | "healthy" = "timeout";
  const validToken = `v1.current.${"a".repeat(86)}.${"b".repeat(43)}`;

  globalThis.fetch = async (input, init = {}) => {
    const url = String(input);
    const body = init.body ? JSON.parse(String(init.body)) : {};
    if (url === "https://guard.test/api/check") {
      if (!body.operation) {
        return Response.json({ mode: "observe", action: "allow", would_block: false, status: 200, reasons: [], stats: { requests: 1, distinct_paths: 1 } });
      }
      if (phase === "timeout") throw new DOMException("Timed out", "TimeoutError");
      if (phase === "store_503") return Response.json({ status: "unavailable", retry_after: 1 }, { status: 503 });
      if (phase === "malformed") return new Response("not-json", { status: 200 });
      if (body.operation === "issue") return Response.json({ status: "issued", token: validToken, expires_at: 2_100_000_000 }, { status: 201 });
      return Response.json({ status: "accepted" }, { status: 200 });
    }
    if (url === "https://resend.test/emails") {
      emails++;
      return Response.json({ id: `mail-${emails}` });
    }
    throw new Error(`unexpected external call ${url}`);
  };

  // Missing grant must return 400 grant_invalid (not 503 outage) and never call Resend.
  const noGrant = await signupPOST(new Request("https://esp-atlas.test/api/newsletter", {
    method: "POST",
    headers: { "content-type": "application/json", "x-real-ip": "198.51.100.40" },
    body: JSON.stringify({ email: "person@example.test", consent: true, website: "", board: b.id, board_name: b.name, board_sig: b.sig }),
  }));
  assert.equal(noGrant.status, 400);
  assert.deepEqual(await noGrant.json(), { error: "grant_invalid" });
  assert.equal(emails, 0);

  // Timeout, store 503, and malformed guard response must fail closed (503) on both issue and consume, never calling Resend.
  for (const failurePhase of ["timeout", "store_503", "malformed"] as const) {
    phase = failurePhase;
    const issueRes = await issuePOST(new Request("https://esp-atlas.test/api/form-grant", {
      method: "POST",
      headers: { "content-type": "application/json", origin: "https://esp-atlas.test", "x-real-ip": "198.51.100.40" },
      body: JSON.stringify({ action: "newsletter_signup", board: b.id, board_name: b.name, board_sig: b.sig }),
    }));
    assert.equal(issueRes.status, 503, `issue ${failurePhase} must fail closed`);

    const consumeRes = await signupPOST(new Request("https://esp-atlas.test/api/newsletter", {
      method: "POST",
      headers: { "content-type": "application/json", "x-real-ip": "198.51.100.40" },
      body: JSON.stringify({ email: "person@example.test", consent: true, website: "", board: b.id, board_name: b.name, board_sig: b.sig, grant: validToken }),
    }));
    assert.equal(consumeRes.status, 503, `consume ${failurePhase} must fail closed`);
    assert.equal(consumeRes.headers.get("retry-after"), "1");
    assert.equal(emails, 0);
  }

  // Recovery: once guard recovers, issue + signup succeed cleanly.
  phase = "healthy";
  const recoveredIssue = await issuePOST(new Request("https://esp-atlas.test/api/form-grant", {
    method: "POST",
    headers: { "content-type": "application/json", origin: "https://esp-atlas.test", "x-real-ip": "198.51.100.40" },
    body: JSON.stringify({ action: "newsletter_signup", board: b.id, board_name: b.name, board_sig: b.sig }),
  }));
  assert.equal(recoveredIssue.status, 201);
  const { grant } = await recoveredIssue.json() as { grant: string };
  const recoveredSignup = await signupPOST(new Request("https://esp-atlas.test/api/newsletter", {
    method: "POST",
    headers: { "content-type": "application/json", "x-real-ip": "198.51.100.40" },
    body: JSON.stringify({ email: "person@example.test", consent: true, website: "", board: b.id, board_name: b.name, board_sig: b.sig, grant }),
  }));
  assert.equal(recoveredSignup.status, 202);
  assert.equal(emails, 1);
});
