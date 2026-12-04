"use client";

import { track } from "@/lib/analytics";
import { builtFunding, donateLinks } from "@/lib/donate";

// Donations (SPEC-monetization.md §3): GitHub Sponsors and Ko-fi, from .github/FUNDING.yml as inlined at build.
// Renders nothing when FUNDING.yml names neither. `list` = footer <li> items; `inline` = the firmware page's closing
// line. Event params reuse GA4 dimensions already registered or collected (link_type, surface): 47 of GA4's 50 slots
// are taken. Strings are proposals for the owner (SPEC-monetization.md §6).
export default function DonateLink({ placement, variant }: { placement: "footer" | "firmware"; variant: "list" | "inline" }) {
  const links = donateLinks(builtFunding());
  if (links.length === 0) return null;
  const anchor = (link: (typeof links)[number], text: string) => (
    <a
      href={link.href}
      target="_blank"
      rel="noopener"
      className="donate-link"
      onClick={() => track("donate_click", { link_type: link.target, surface: placement })}
    >
      {text}
    </a>
  );
  if (variant === "list") {
    return (
      <>
        {links.map((link) => (
          <li key={link.target}>{anchor(link, link.target === "github_sponsors" ? "Sponsor on GitHub" : "Support on Ko-fi")}</li>
        ))}
      </>
    );
  }
  return (
    <p className="donate-inline">
      esp-atlas is free, and every record keeps its sources. Support it:{" "}
      {links.map((link, i) => (
        <span key={link.target}>
          {i > 0 && " · "}
          {anchor(link, link.label)}
        </span>
      ))}
    </p>
  );
}
