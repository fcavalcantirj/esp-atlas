// The newsletter's subscribers, in our own private store (SPEC-monetization.md §4; owner 2026-12-01: the Resend key Vercel's
// integration made is send-only, so Resend holds no contacts). Upstash Redis through its documented REST API: the JSON
// command array in a POST body, `Authorization: Bearer <token>`, `{"result"}` or `{"error"}` back. Vercel's Upstash
// integration sets KV_REST_API_URL and KV_REST_API_TOKEN, server-side only.
//
// The store never holds an address in clear. A subscriber's id is an HMAC of the lowercased address. The address itself
// is AES-256-GCM sealed. Both keys are derived (HKDF) from NEWSLETTER_SIGNING_SECRET, so rotating that secret orphans
// the list: everyone signs up again.
//
//   nl:e:<id>                    the sealed address
//   nl:s:<id>                    set of the boards it follows
//   nl:b:<board>                 set of the ids following that board
//   nl:sent:<week>:<board>:<id>  "this week's email went out", claimed with SET NX before the send, kept 35 days
import { createCipheriv, createDecipheriv, createHmac, hkdfSync, randomBytes } from "node:crypto";

const SENT_TTL_S = 35 * 86_400;

export class StoreError extends Error {}

function derive(secret: string, label: string): Buffer {
  return Buffer.from(hkdfSync("sha256", secret, "esp-atlas newsletter", label, 32));
}

export function subscriberId(email: string, secret: string): string {
  return createHmac("sha256", derive(secret, "subscriber id v1")).update(email.trim().toLowerCase()).digest("hex");
}

export function sealEmail(email: string, secret: string): string {
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", derive(secret, "address seal v1"), iv);
  const body = Buffer.concat([cipher.update(email, "utf8"), cipher.final()]);
  return Buffer.concat([iv, cipher.getAuthTag(), body]).toString("base64url");
}

/** The address, or null when the value was not sealed with this secret. */
export function openEmail(sealed: string, secret: string): string | null {
  try {
    const raw = Buffer.from(sealed, "base64url");
    if (raw.length < 29) return null;
    const decipher = createDecipheriv("aes-256-gcm", derive(secret, "address seal v1"), raw.subarray(0, 12));
    decipher.setAuthTag(raw.subarray(12, 28));
    return Buffer.concat([decipher.update(raw.subarray(28)), decipher.final()]).toString("utf8");
  } catch {
    return null;
  }
}

export interface StoreConfig {
  url: string;
  token: string;
  secret: string;
  fetch?: typeof fetch;
}

export function createStore(cfg: StoreConfig) {
  const doFetch = cfg.fetch ?? fetch;

  /** One Redis command. Throws StoreError naming the command and the HTTP status (never a value). */
  async function cmd(...args: (string | number)[]): Promise<unknown> {
    const name = String(args[0]);
    let res: Response;
    try {
      res = await doFetch(cfg.url, {
        method: "POST",
        headers: { authorization: `Bearer ${cfg.token}`, "content-type": "application/json" },
        body: JSON.stringify(args.map(String)),
        signal: AbortSignal.timeout(10_000),
      });
    } catch {
      throw new StoreError(`store: ${name} (network error or timeout)`);
    }
    let data: { result?: unknown; error?: unknown } | null = null;
    try {
      data = await res.json();
    } catch {
      data = null;
    }
    if (!res.ok || !data || "error" in data || !("result" in data)) throw new StoreError(`store: ${name} (HTTP ${res.status})`);
    return data.result;
  }

  const sent = (week: string, board: string, id: string) => `nl:sent:${week}:${board}:${id}`;

  return {
    /** A confirmed subscription. False when the store refused (nothing to tell the person but "try again"). */
    async subscribe(email: string, board: string): Promise<boolean> {
      const id = subscriberId(email, cfg.secret);
      try {
        await cmd("SADD", `nl:s:${id}`, board);
        await cmd("SET", `nl:e:${id}`, sealEmail(email, cfg.secret));
        await cmd("SADD", `nl:b:${board}`, id);
        return true;
      } catch (e) {
        if (e instanceof StoreError) return false;
        throw e;
      }
    },

    /** Stop one board's emails; the last board deletes the sealed address. False when the store refused. */
    async unsubscribe(id: string, board: string): Promise<boolean> {
      try {
        await cmd("SREM", `nl:b:${board}`, id);
        await cmd("SREM", `nl:s:${id}`, board);
        if (Number(await cmd("SCARD", `nl:s:${id}`)) === 0) await cmd("DEL", `nl:e:${id}`);
        return true;
      } catch (e) {
        if (e instanceof StoreError) return false;
        throw e;
      }
    },

    /** The ids following a board, sorted. Throws StoreError. */
    async subscribers(board: string): Promise<string[]> {
      const ids = await cmd("SMEMBERS", `nl:b:${board}`);
      return (Array.isArray(ids) ? ids.map(String) : []).sort();
    },

    /** id -> address for the ids whose sealed address is still there and opens. Throws StoreError. */
    async emails(ids: string[]): Promise<Map<string, string>> {
      const out = new Map<string, string>();
      if (ids.length === 0) return out;
      const values = await cmd("MGET", ...ids.map((id) => `nl:e:${id}`));
      (Array.isArray(values) ? values : []).forEach((v, i) => {
        const email = typeof v === "string" ? openEmail(v, cfg.secret) : null;
        if (email) out.set(ids[i], email);
      });
      return out;
    },

    /** Claim this week's email for one subscriber of one board; false when another run already did. Throws StoreError. */
    async claim(week: string, board: string, id: string): Promise<boolean> {
      return (await cmd("SET", sent(week, board, id), "1", "NX", "EX", SENT_TTL_S)) === "OK";
    },

    /** Give claims back after a refused send, so a later run sends them. Throws StoreError. */
    async release(week: string, board: string, ids: string[]): Promise<void> {
      if (ids.length > 0) await cmd("DEL", ...ids.map((id) => sent(week, board, id)));
    },

    /** How many confirmed subscribers the store holds across every board (the dry run's store-wide count): one sealed
     *  address each. Counted with SCAN, following the cursor to the end (Redis pages it). Throws StoreError. */
    async count(): Promise<number> {
      let cursor = "0";
      let n = 0;
      do {
        const page = await cmd("SCAN", cursor, "MATCH", "nl:e:*", "COUNT", 1000);
        if (!Array.isArray(page) || !Array.isArray(page[1])) throw new StoreError("store: SCAN (unexpected reply)");
        cursor = String(page[0]);
        n += page[1].length;
      } while (cursor !== "0");
      return n;
    },

    /** How many of these subscribers already got this week's email (the dry run). Throws StoreError. */
    async claimed(week: string, board: string, ids: string[]): Promise<number> {
      if (ids.length === 0) return 0;
      const values = await cmd("MGET", ...ids.map((id) => sent(week, board, id)));
      return (Array.isArray(values) ? values : []).filter((v) => v !== null).length;
    },
  };
}

export type SubscriberStore = ReturnType<typeof createStore>;
