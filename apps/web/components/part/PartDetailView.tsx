import BoardFirmware from "@/components/part/BoardFirmware";
import type { Sibling } from "@/lib/sibling-boards";
import BoardFlashCta from "@/components/part/BoardFlashCta";
import BoardImage from "@/components/part/BoardImage";
import ChipFirmware from "@/components/part/ChipFirmware";
import ChipChain from "@/components/part/ChipChain";
import PartBody from "@/components/part/PartBody";
import PartFaq from "@/components/part/PartFaq";
import PartHeader from "@/components/part/PartHeader";
import RelatedParts from "@/components/part/RelatedParts";
import SocHub from "@/components/part/SocHub";
import SourcesList from "@/components/part/SourcesList";
import SpecGroups from "@/components/part/SpecGroups";
import type { RecipeRow } from "@/components/RecipeGroupList";
import TrackedLink from "@/components/TrackedLink";
import WhereToBuy from "@/components/part/WhereToBuy";
import type { BuyLink } from "@/lib/buy";
import NewsletterSignup, { NewsletterCta, type SignupBoard } from "@/components/NewsletterSignup";
import { citedGettingStarted } from "@/lib/getting-started";
import VerifyBoard from "@/components/verify/VerifyBoard";
import type { Firmware, PartDetail } from "@/lib/api";
import { asStringArray } from "@/lib/frontmatter";
import { editSourceUrl, newIssueUrl, viewSourceUrl } from "@/lib/github";

// Presentational: used by the server-rendered page and by the client fallback.
// boardFirmwareRows is only fetched server-side (board pages, see
// app/parts/[id]/page.tsx) — the client fallback renders without it, same
// graceful degradation as everything else on a cold API. chipFirmware likewise
// (SoC pages only, already filtered to the chip).
export default function PartDetailView({
  part,
  boardFirmwareRows = null,
  siblings = [],
  chipFirmware = [],
  buyLinks = [],
  newsletter = [],
}: {
  part: PartDetail;
  boardFirmwareRows?: RecipeRow[] | null;
  /** Same-chip boards with recipes, for a board with none (lib/sibling-boards.ts); navigation only. */
  siblings?: Sibling[];
  chipFirmware?: Firmware[];
  /** Where to buy (SPEC-monetization.md §2), resolved server-side with the owner's affiliate env applied. */
  buyLinks?: BuyLink[];
  /** The newsletter signup's board, signed server-side; [] when the newsletter is off (SPEC-monetization.md §4). */
  newsletter?: SignupBoard[];
}) {
  const notes = asStringArray(part.frontmatter.notes);
  // Cited first-flash gotchas (schema `first_flash_notes`): the one kind of note
  // that must not read like the rest. A brand-new C5-DevKitC-1 shipped without
  // its J5 jumper and cost a day; the fact was in the user guide all along.
  const gotchas = asStringArray(part.frontmatter.first_flash_notes);
  // A SoC page is the hub for everything built on the chip: the list is promoted
  // to the main column (SocHub) and the aside only points at it.
  const isHub = part.type === "soc" && part.related.length > 0;
  // The record's cited getting-started guide, shown in the verify area (cite-or-omit: lib/getting-started.ts).
  const gettingStarted = part.type === "board" ? citedGettingStarted(part) : null;
  const issueUrl = newIssueUrl({
    title: `Data issue: ${part.name} (${part.id})`,
    body: `Part: ${part.name} (\`${part.id}\`)\nFile: \`${part._path}\`\n\n**What is wrong:**\n\n\n**Official source that shows the correct value:**\n\n`,
  });

  return (
    <div className="part-layout">
      <div className="part-main">
        <PartHeader part={part} />
        {/* Above the fold, one click to #board-firmware — it otherwise sits dead
            last on the page and page_view -> flash_open conversion was ~0.
            (Renders nothing itself for non-board parts or empty/null rows.) */}
        <BoardFlashCta partType={part.type} partId={part.id} rows={boardFirmwareRows} />
        {/* The newsletter's one-line CTA (SPEC-monetization.md §4): the form itself stays at the bottom. */}
        {part.type === "board" && <NewsletterCta boards={newsletter} surface="board" />}
        {/* Specs + the picture first — what a maker wants to see the moment they land.
            Verify (Web Serial) moved to the bottom; the header CTA jumps to it. */}
        {part.type === "board" && <BoardImage part={part} />}
        <SpecGroups part={part} />
        <ChipChain part={part} />
        <PartBody body={part.body} />
        {part.type === "board" && boardFirmwareRows !== null && <BoardFirmware rows={boardFirmwareRows} siblings={siblings} />}
        {isHub && <SocHub part={part} />}
        {part.type === "soc" && <ChipFirmware part={part} firmware={chipFirmware} />}
        {part.type === "soc" && <PartFaq items={part.faq} />}
        {(notes.length > 0 || gotchas.length > 0) && (
          <section aria-label="Notes">
            <h2>Notes</h2>
            {gotchas.length > 0 && (
              <div className="part-gotcha" role="note" aria-label="Before you flash">
                <p className="part-gotcha-title">Before you flash</p>
                <ul className="part-gotcha-list">
                  {gotchas.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              </div>
            )}
            {notes.length > 0 && (
              <ul className="part-notes">
                {notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            )}
          </section>
        )}
        {part.type === "board" && (
          <div id="verify" className="verify-anchor">
            <VerifyBoard
              boardName={part.name}
              board={{ soc: part.soc_ref, flashMb: part.flash_mb, psramMb: part.psram_mb }}
              defaultBoardId={part.id}
            />
            {gettingStarted && (
              <p className="verify-getting-started">
                <TrackedLink href={gettingStarted} linkType="source" extra={{ part_id: part.id, field: "getting_started" }}>
                  Official getting-started guide
                </TrackedLink>
              </p>
            )}
          </div>
        )}
        {part.type === "board" && <NewsletterSignup boards={newsletter} surface="board" />}
      </div>
      <aside className="part-aside" aria-label="Sources and related parts">
        <div className="aside-card">
          <h2>Sources</h2>
          <SourcesList part={part} />
        </div>
        <div className="aside-card">
          <h2>Contribute</h2>
          <ul className="aside-links">
            <li>
              <TrackedLink href={editSourceUrl(part._path)} linkType="github_edit" extra={{ part_id: part.id }}>
                Edit this record on GitHub
              </TrackedLink>
            </li>
            <li>
              <TrackedLink href={viewSourceUrl(part._path)} linkType="github_view" extra={{ part_id: part.id }}>
                View the markdown source
              </TrackedLink>
            </li>
            <li>
              <TrackedLink href={issueUrl} linkType="new_issue" extra={{ part_id: part.id }}>
                Report a wrong or missing spec
              </TrackedLink>
            </li>
          </ul>
        </div>
        <div className="aside-card">
          <h2>Related parts</h2>
          {isHub ? (
            <p className="aside-pointer">
              <a href="#on-chip">
                All {part.related.length} boards and modules on this chip
              </a>
            </p>
          ) : (
            <RelatedParts part={part} />
          )}
        </div>
        {part.type === "board" && <WhereToBuy boardId={part.id} links={buyLinks} />}
      </aside>
    </div>
  );
}
