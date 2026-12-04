import { popularityGlance, type PopularityInput } from "@/lib/format";

// SPEC-firmware-popularity.md §2: the card's "at a glance" popularity line.
// Not a link -- the card itself already links to the firmware. Shared by
// FirmwareCard (Firmware.popularity) and ExamplesGrid (FirmwareExample's own
// stars/forks), which read from different shapes but land on the same input.
// `scopeInTitle` (the home's first-screen cards, owner 2026-11-30): the "GitHub repo · as of …" provenance is not
// drawn as its own line; it stays in the glance's title and aria-label (both already carry it), and the record page
// keeps the full line. Everywhere else the line is drawn.
export default function PopularityGlance({ popularity, scopeInTitle = false }: {
  popularity: PopularityInput | null | undefined;
  scopeInTitle?: boolean;
}) {
  const glance = popularityGlance(popularity);
  if (!glance) return null;

  return (
    <span className="popularity-glance" aria-label={glance.ariaLabel} title={glance.title}>
      {glance.stars && (
        <span className="popularity-glance-metric">
          <span aria-hidden="true">★ </span>
          {glance.stars}
        </span>
      )}
      {glance.stars && glance.forks && <span aria-hidden="true"> · </span>}
      {glance.forks && (
        <span className="popularity-glance-metric">
          <span aria-hidden="true">⑂ </span>
          {glance.forks}
        </span>
      )}
      {!scopeInTitle && <span className="popularity-glance-scope">{glance.scope}</span>}
    </span>
  );
}
