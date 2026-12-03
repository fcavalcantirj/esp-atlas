"use client";

import Image from "next/image";
import Link from "next/link";
import PopularityGlance from "@/components/PopularityGlance";
import { track } from "@/lib/analytics";
import { firmwareMark } from "@/lib/firmware-mark";
import type { HomeCard } from "@/lib/home-order";
import { exampleHref, SHELF_SEE_ALL } from "@/lib/routes";

// The home's first screen (site-360 leftovers S2b, owner 2026-11-29/30): the most-wanted firmware as small cards,
// each with the project's own mark (cited, jr/firmware_logo.py) or a monogram of its name. One card per row on a phone
// (the home revamp, 2026-12-03: 9 whole above the fold at 390x844), up to 4 columns on a desktop (app/home.css). Text
// is the record's name, its description and its recipe count; the mark links with the card to the firmware page.
function Mark({ name, card }: { name: string; card: HomeCard }) {
  const mark = firmwareMark(name, card.example.logo);
  if (mark.type === "image") {
    return (
      <span className="home-card-mark home-card-mark--image">
        <Image src={mark.src} alt={mark.alt} fill sizes="48px" unoptimized={mark.unoptimized} className="home-card-img" />
      </span>
    );
  }
  if (mark.type === "emoji") {
    return <span className="home-card-mark home-card-mark--emoji" role="img" aria-label={`${mark.label} emoji`}>{mark.text}</span>;
  }
  return <span className="home-card-mark home-card-mark--monogram" aria-hidden="true">{mark.text}</span>;
}

export default function FirmwareGrid({ cards, labelledBy }: { cards: HomeCard[]; labelledBy: string }) {
  if (cards.length === 0) return null;
  const all = SHELF_SEE_ALL["run-firmware"];
  return (
    <section className="home-grid-section" aria-labelledby={labelledBy}>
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
                <Mark name={name} card={card} />
                <span className="home-card-name">{name}</span>
                {example.description && <span className="home-card-desc">{example.description}</span>}
                <span className="home-card-meta">
                  <span className="home-card-line">
                    Flash guide ·{" "}
                    <span className="home-card-count">{example.count} {example.count === 1 ? "board" : "boards"}</span>
                  </span>
                  <PopularityGlance popularity={example} scopeInTitle />
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      <p className="home-grid-more">
        <Link href={all.href} className="example-group-seeall"
          onClick={() => track("shelf_see_all", { shelf: "home_grid", href: all.href })}>
          {all.label} ›
        </Link>
      </p>
    </section>
  );
}
