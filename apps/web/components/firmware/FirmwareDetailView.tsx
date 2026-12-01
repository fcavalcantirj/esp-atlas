import Link from "next/link";
import type { ReactNode } from "react";
import DonateLink from "@/components/DonateLink";
import FirmwareReadme from "@/components/firmware/FirmwareReadme";
import FirmwareViewTracker from "@/components/firmware/FirmwareViewTracker";
import JsonLd from "@/components/JsonLd";
import NewsletterSignup, { NewsletterCta, type SignupBoard } from "@/components/NewsletterSignup";
import RecipeGroupList from "@/components/RecipeGroupList";
import TrackedLink from "@/components/TrackedLink";
import type { Firmware, PartRecord, Recipe } from "@/lib/api";
import { firmwareCategoryLabel, repositorySnapshot } from "@/lib/format";
import type { RepoReadme } from "@/lib/readme";
import { firmwareBoardRows } from "@/lib/recipe-rows";
import { firmwareGraph } from "@/lib/structured-data";

// Presentational firmware hub: the project's identity plus the reverse view —
// every board a recipe targets it for, grouped by trust tier, each with its
// flash action. Used by the server-rendered page and the client fallback.

function Chips({ values, on }: { values: string[]; on?: boolean }) {
  if (values.length === 0) return null;
  return (
    <span className="spec-chips">
      {values.map((v) => (
        <span key={v} className={`spec-chip${on ? " spec-chip--on" : ""}`}>
          {v}
        </span>
      ))}
    </span>
  );
}

export default function FirmwareDetailView({
  firmware,
  recipes,
  parts,
  readme = null,
  readmeSection,
  newsletterBoards = [],
}: {
  firmware: Firmware;
  recipes: Recipe[];
  parts: PartRecord[];
  /** Resolved by the caller (server-fetched on the SSR path, client-fetched on
   * the cold-API fallback) -- this stays a plain, synchronous component so it
   * can render from both a server component and FirmwareDetailClient. */
  readme?: RepoReadme | null;
  /** Server pages stream this optional section after core identity and recipes. */
  readmeSection?: ReactNode;
  /** The newsletter signup's board choices, signed server-side; [] when the newsletter is off (SPEC-monetization.md §4). */
  newsletterBoards?: SignupBoard[];
}) {
  const rows = firmwareBoardRows(recipes, parts, firmware);
  const dek = firmware.summary;

  const details: { label: string; value: ReactNode }[] = [];
  if (firmware.maintainer) details.push({ label: "Maintainer", value: firmware.maintainer });
  if (firmware.license) details.push({ label: "License", value: firmware.license });
  if (firmware.distribution.length > 0) details.push({ label: "Distribution", value: <Chips values={firmware.distribution} /> });
  if (firmware.capabilities.length > 0) details.push({ label: "Capabilities", value: <Chips values={firmware.capabilities} on /> });
  if (firmware.socs.length > 0) details.push({ label: "Chip families", value: <Chips values={firmware.socs} /> });

  return (
    <main id="main" className="container container--wide" tabIndex={-1}>
      <JsonLd data={firmwareGraph(firmware, recipes, parts)} />
      <FirmwareViewTracker firmware={firmware} />
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link href="/">Home</Link>
        <span aria-hidden="true">›</span>
        <Link href="/firmware">Firmware</Link>
        <span aria-hidden="true">›</span>
        <span aria-current="page">{firmware.name}</span>
      </nav>
      <h1>{firmware.name}</h1>
      <p className="lead">
        <span className="badge">{firmwareCategoryLabel(firmware.category)}</span>{" "}
        <TrackedLink href={firmware.url} linkType="source" extra={{ firmware_id: firmware.id }}>
          View the repo
        </TrackedLink>
      </p>
      <NewsletterCta boards={newsletterBoards} surface="firmware" />
      {dek && dek.length > 0 && (
        <>
          <p className="firmware-dek">{dek}</p>
          <p className="firmware-dek-marker muted">auto-summary</p>
        </>
      )}
      {firmware.popularity && (firmware.popularity.stars != null || firmware.popularity.forks != null) && (
        <p className="firmware-popularity">
          {firmware.popularity.stars != null && <><span className="firmware-popularity-figure">{firmware.popularity.stars}</span> stars</>}
          {firmware.popularity.forks != null && (
            <>
              {firmware.popularity.stars != null && " · "}
              <span className="firmware-popularity-figure">{firmware.popularity.forks}</span> forks
            </>
          )}
          <span className="popularity-glance-scope">{repositorySnapshot(firmware.popularity)}</span>
        </p>
      )}
      {details.length > 0 && (
        <section aria-label="Details">
          <dl className="spec-dl">
            {details.map((d) => (
              <div key={d.label} style={{ display: "contents" }}>
                <dt>{d.label}</dt>
                <dd>{d.value}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      <section className="firmware-boards" aria-labelledby="firmware-boards">
        <h2 id="firmware-boards">Boards with a recipe, by trust tier</h2>
        {rows.length === 0 ? <p className="muted">No boards recorded for this firmware yet.</p> : <RecipeGroupList rows={rows} />}
      </section>
      {readmeSection ?? <FirmwareReadme firmware={firmware} readme={readme} />}
      <NewsletterSignup boards={newsletterBoards} surface="firmware" />
      <DonateLink placement="firmware" variant="inline" />
    </main>
  );
}
