// Donations (SPEC-monetization.md §3). The single source is .github/FUNDING.yml, GitHub's own file: next.config.ts
// parses it at build and inlines the two handles (NEXT_PUBLIC_FUNDING_GITHUB / NEXT_PUBLIC_FUNDING_KOFI); a key that is
// absent or not a plain handle renders no link. CI keeps the file in agreement with the owner's repo variables
// SPONSORS_URL / KOFI_URL (scripts/funding_check.py). Self-contained: no catalog, ranking or search import.

export interface Funding {
  github?: string;
  ko_fi?: string;
}

export interface DonateLink {
  target: "github_sponsors" | "kofi";
  label: string;
  href: string;
}

const HANDLE = /^[A-Za-z0-9][A-Za-z0-9_-]{0,38}$/;

function handle(raw: string): string | undefined {
  let v = raw.replace(/\s+#.*$/, "").trim();
  const list = /^\[(.*)\]$/.exec(v);
  if (list) {
    const items = list[1].split(",").map((s) => s.trim()).filter(Boolean);
    if (items.length !== 1) return undefined;
    v = items[0];
  }
  v = v.replace(/^(['"])(.*)\1$/, "$2");
  return HANDLE.test(v) ? v : undefined;
}

/** The GitHub Sponsors and Ko-fi handles of a FUNDING.yml text; other platforms are ignored. */
export function parseFunding(text: string | undefined | null): Funding {
  const out: Funding = {};
  for (const line of (text ?? "").split(/\r?\n/)) {
    const m = /^(github|ko_fi):(.*)$/.exec(line);
    if (!m) continue;
    const h = handle(m[2]);
    if (h) out[m[1] as keyof Funding] = h;
  }
  return out;
}

/** Render-ready links, GitHub Sponsors first; only for valid handles. */
export function donateLinks(funding: Funding): DonateLink[] {
  const links: DonateLink[] = [];
  if (funding.github && HANDLE.test(funding.github)) {
    links.push({ target: "github_sponsors", label: "GitHub Sponsors", href: `https://github.com/sponsors/${funding.github}` });
  }
  if (funding.ko_fi && HANDLE.test(funding.ko_fi)) {
    links.push({ target: "kofi", label: "Ko-fi", href: `https://ko-fi.com/${funding.ko_fi}` });
  }
  return links;
}

/** The handles next.config.ts inlined at build (each is undefined when FUNDING.yml lacks it). */
export function builtFunding(): Funding {
  return { github: process.env.NEXT_PUBLIC_FUNDING_GITHUB || undefined, ko_fi: process.env.NEXT_PUBLIC_FUNDING_KOFI || undefined };
}
