import RecipeGroupList, { type RecipeRow } from "@/components/RecipeGroupList";
import TrackedLink from "@/components/TrackedLink";
import Link from "next/link";
import { contributingUrl } from "@/lib/github";
import { SIBLING_HEADING, SIBLING_NOTE, type Sibling } from "@/lib/sibling-boards";

// Board page section: every recipe targeting this board, grouped by trust
// tier, each with its Flash Wizard action (SPEC-wizard.md P2b).
export default function BoardFirmware({ rows, siblings = [] }: { rows: RecipeRow[]; siblings?: Sibling[] }) {
  return (
    <section className="board-firmware" aria-labelledby="board-firmware">
      {/* tabIndex so the above-the-fold CTA (BoardFlashCta) can move keyboard
          focus here on click, not just scroll -- heading stays out of the
          normal tab order otherwise. */}
      <h2 id="board-firmware" tabIndex={-1}>
        Firmware for this board
      </h2>
      {rows.length === 0 ? (
        <p className="muted">
          No firmware recipes yet —{" "}
          <TrackedLink href={contributingUrl()} linkType="contributing">
            help add one
          </TrackedLink>
          .
        </p>
      ) : (
        <RecipeGroupList rows={rows} />
      )}
      {rows.length === 0 && siblings.length > 0 && (
        <div className="board-siblings">
          <h3>{SIBLING_HEADING}</h3>
          <p className="muted">{SIBLING_NOTE}</p>
          <ul>
            {siblings.map((s) => (
              <li key={s.id}>
                <Link href={`/parts/${encodeURIComponent(s.id)}`}>{s.name}</Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
