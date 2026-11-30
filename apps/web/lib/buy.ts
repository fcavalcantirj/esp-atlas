// Where to buy (SPEC-monetization.md §2). The entries come from GET /buy/{board} (data/buy.json, written only by
// scripts/buy_resolver.py). Affiliate tags are the owner's accounts, read from SERVER env named after the store's
// registrable domain (AFFILIATE_ADAFRUIT_COM, AFFILIATE_M5STACK_COM, ...). No variable, or a value that does not make
// a safe https link: the maker's plain product page, and no "affiliate link" label.
// Self-contained on purpose: scripts/monetization_guard.py allows this module no catalog, ranking or search import.

export interface BuyEntry {
  vendor: string;
  url: string;
  kind: "maker-store" | "distributor";
  proof: "cited-product-page" | "doc-table-column" | "doc-sku";
  evidence: { cited_url: string; sku?: string; column?: string };
  verified: string;
}

export interface BuyLink {
  vendor: string;
  kind: BuyEntry["kind"];
  /** The store's own host (from the entry URL, not the possibly wrapped affiliate href): GA4's registered `host`. */
  host: string;
  href: string;
  affiliate: boolean;
}

const SECOND_LEVEL = new Set(["co", "com", "net", "org", "ac", "gov", "edu", "or", "ne", "go"]);
const SAFE_PARAM = /^[A-Za-z0-9._~-]+$/;

function httpsUrl(value: string): URL | null {
  try {
    const u = new URL(value);
    return u.protocol === "https:" && u.hostname ? u : null;
  } catch {
    return null;
  }
}

function registrableDomain(host: string): string {
  const labels = host.toLowerCase().replace(/\.$/, "").split(".").filter(Boolean);
  if (labels.length >= 3 && labels[labels.length - 1].length === 2 && SECOND_LEVEL.has(labels[labels.length - 2])) {
    return labels.slice(-3).join(".");
  }
  return labels.slice(-2).join(".");
}

/** "AFFILIATE_ADAFRUIT_COM" for any adafruit.com URL; null when the URL does not parse. */
export function affiliateEnvName(url: string): string | null {
  const u = httpsUrl(url);
  if (!u) return null;
  return `AFFILIATE_${registrableDomain(u.hostname).toUpperCase().replace(/[^A-Z0-9]/g, "_")}`;
}

/** The link to render for `url` given the store's tag value: a `{url}` template wraps the encoded product URL; any other
 * value is a query string appended to it. Anything that does not yield a clean https URL leaves the plain link. */
export function applyAffiliate(url: string, tag: string | undefined): { href: string; affiliate: boolean } {
  const plain = { href: url, affiliate: false };
  const value = (tag ?? "").trim();
  if (!value || !httpsUrl(url)) return plain;
  if (value.includes("{url}")) {
    const wrapped = httpsUrl(value.split("{url}").join(encodeURIComponent(url)));
    return wrapped && !value.startsWith("{url}") ? { href: wrapped.toString(), affiliate: true } : plain;
  }
  const pairs = value.replace(/^\?/, "").split("&");
  const out = new URL(url);
  for (const pair of pairs) {
    const [key, val, ...rest] = pair.split("=");
    if (rest.length || val === undefined || !SAFE_PARAM.test(key ?? "") || !SAFE_PARAM.test(val)) return plain;
    out.searchParams.set(key, val);
  }
  return { href: out.toString(), affiliate: true };
}

/** Render-ready links for a board: https entries only, each with its own store's tag applied. */
export function buyLinks(entries: BuyEntry[] | undefined, env: Record<string, string | undefined>): BuyLink[] {
  const links: BuyLink[] = [];
  for (const e of entries ?? []) {
    const store = httpsUrl(e.url);
    if (!store) continue;
    const name = affiliateEnvName(e.url);
    const { href, affiliate } = applyAffiliate(e.url, name ? env[name] : undefined);
    links.push({ vendor: e.vendor, kind: e.kind, host: store.host, href, affiliate });
  }
  return links;
}
