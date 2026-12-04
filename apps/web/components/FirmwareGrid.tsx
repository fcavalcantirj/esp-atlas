"use client";

import Link from "next/link";
import FirmwareMark from "@/components/FirmwareMark";
import PopularityGlance from "@/components/PopularityGlance";
import { track } from "@/lib/analytics";
import type { HomeCard } from "@/lib/home-order";
import { exampleHref, SHELF_SEE_ALL } from "@/lib/routes";

// The home's firmware roll (IA-r1 job 2, "show me what I can run"): the 12 most-wanted firmware in home-order.json's
// order (8 by search demand, 4 by stars). Each tile carries data, never decoration: the cited mark, the name, how many
// boards have a recipe, a rail mark when the browser itself can flash it (lib/flash-rail), and the GitHub glance with its
// "as of" provenance in the title. Two columns on a phone, six on a desktop (app/home.css).
function RailMark() {
  return (
    <span className="rail-mark" role="img" aria-label="Flashes in the browser" title="Flashes in the browser">
      <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
        <path d="M9.5 1 3 9h4.2L6 15l7-8.4H8.6L9.5 1Z" fill="currentColor" />
      </svg>
    </span>
  );
}

export default function FirmwareGrid({ cards, rails, total }: { cards: HomeCard[]; rails: string[]; total: number }) {
  if (cards.length === 0) return null;
  const all = SHELF_SEE_ALL["run-firmware"];
  const rail = new Set(rails);
  return (
    <section className="firmware-roll console-section" aria-labelledby="roll-title">
      <div className="console-section-head">
        <h2 id="roll-title" className="console-section-title">Firmware</h2>
        <Link href={all.href} className="console-section-all"
          onClick={() => track("shelf_see_all", { shelf: "home_grid", href: all.href })}>
          All {total} ›
        </Link>
      </div>
      <ul className="home-grid">
        {cards.map((card) => {
          const { example } = card;
          const name = example.name || example.label.replace(/^Run /, "");
          return (
            <li key={example.id}>
              <Link
                href={exampleHref(example)}
                className="home-card"
                data-slot={card.source ?? "api"}
                onClick={() => track("example_click", { example: example.id, kind: example.kind })}
              >
                <FirmwareMark name={name} logo={example.logo} />
                <span className="home-card-name">{name}</span>
                <span className="home-card-meta">
                  <span className="home-card-line">
                    <span className="home-card-count">{example.count} {example.count === 1 ? "board" : "boards"}</span>
                  </span>
                  <span className="home-card-stats">
                    <PopularityGlance popularity={example} scopeInTitle />
                    {rail.has(example.firmware) && <RailMark />}
                  </span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
