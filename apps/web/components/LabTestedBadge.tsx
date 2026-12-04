import type { Recipe } from "@/lib/api";
import { labBadge } from "@/lib/lab-badge";

// "REAL TESTED BY ATLAS JR" (the owner's copy), glowing, on the exact version the hardware lab booted. Renders
// nothing unless lib/lab-badge.ts says the recipe carries a cited `tested: boots` fact. Styles: app/lab-badge.css.
export default function LabTestedBadge({ recipe, boardName }: { recipe: Recipe; boardName: string }) {
  const b = labBadge(recipe, boardName);
  if (!b) return null;
  return (
    <a className="lab-badge" href={b.href} target="_blank" rel="noopener noreferrer" aria-label={b.label} title={b.label}>
      <span className="lab-badge__mark">{b.text}</span>
      <span className="lab-badge__detail">{b.detail}</span>
    </a>
  );
}
