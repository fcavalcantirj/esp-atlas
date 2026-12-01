"use client";

import { track } from "@/lib/analytics";
import type { BuyLink } from "@/lib/buy";

// Where to buy (SPEC-monetization.md §2): the maker's own store page for exactly this board, proven by
// scripts/buy_resolver.py from the pages the record cites. The last card of the aside, so no existing card moves;
// renders nothing without a link. The event reuses GA4's registered `part_id` and `host` (47 of 50 custom-dimension
// slots are taken); `vendor` still shows in DebugView. Strings are proposals for the owner (SPEC-monetization.md §6).
export default function WhereToBuy({ boardId, links }: { boardId: string; links: BuyLink[] }) {
  if (links.length === 0) return null;
  return (
    <div className="aside-card where-to-buy">
      <h2>Where to buy</h2>
      <ul className="aside-links">
        {links.map((link) => (
          <li key={link.href}>
            <a
              href={link.href}
              target="_blank"
              rel={link.affiliate ? "sponsored noopener" : "noreferrer"}
              onClick={() =>
                track("buy_click", { part_id: boardId, host: link.host, vendor: link.vendor, kind: link.kind, affiliate: link.affiliate })
              }
            >
              {link.vendor} store <span aria-hidden="true">↗</span>
            </a>
            {link.affiliate && <span className="buy-affiliate">affiliate link</span>}
          </li>
        ))}
      </ul>
      <p className="buy-note">The maker&apos;s own page for this exact board. A store link never changes a board&apos;s specs, tier or ranking.</p>
    </div>
  );
}
