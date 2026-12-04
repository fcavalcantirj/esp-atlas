import Link from "next/link";
import { readChanges, weekCounts, type ChangeRecord, type Changes } from "@/lib/changes";

// /status's ALIVE block (docs/DARK-FACTORY.md ⑦): what the factory changed this week, from git at build
// (scripts/changes-this-week.mjs), and the data-completion gauge's newest row. Nothing here is live or editorial:
// no build data, no block.
const KIND_LABEL = { boards: "boards", firmware: "firmware", recipes: "recipes" } as const;
type Kind = keyof typeof KIND_LABEL;

function href(kind: Kind, r: ChangeRecord): string {
  if (kind === "boards") return `/parts/${encodeURIComponent(r.id)}`;
  if (kind === "firmware") return `/firmware/${encodeURIComponent(r.id)}`;
  const firmware = r.id.includes("__") ? r.id.slice(r.id.indexOf("__") + 2) : r.id;
  return `/firmware/${encodeURIComponent(firmware)}#recipe-${encodeURIComponent(r.id)}`;
}

function Names({ kind, items, verb }: { kind: Kind; items: ChangeRecord[]; verb: string }) {
  if (items.length === 0) return null;
  return (
    <p className="factory-kind">
      {verb} {items.length} {KIND_LABEL[kind]}:{" "}
      {items.map((r, i) => (
        <span key={r.id}>{i > 0 && ", "}<Link href={href(kind, r)}>{r.name}</Link></span>
      ))}
    </p>
  );
}

export default function FactoryBlock({ changes = readChanges() }: { changes?: Changes | null }) {
  if (!changes) return null;
  const week = weekCounts(changes);
  const removed = changes.removed.boards + changes.removed.firmware + changes.removed.recipes;
  const g = changes.gauge;
  return (
    <section id="factory" className="console-section factory" aria-labelledby="factory-title">
      <div className="console-section-head">
        <h2 id="factory-title" className="console-section-title">Factory</h2>
        <span className="console-section-all">as of {changes.as_of.slice(0, 10)}</span>
      </div>
      <div className="factory-body">
        <p className="factory-line">
          Last {changes.window_days} days: <strong>+{week.added}</strong> records added · <strong>{week.updated}</strong> updated
          {removed > 0 ? ` · ${removed} removed` : ""}
        </p>
        {(["boards", "firmware", "recipes"] as Kind[]).map((k) => <Names key={`a-${k}`} kind={k} items={changes.added[k]} verb="Added" />)}
        {(["boards", "firmware"] as Kind[]).map((k) => <Names key={`m-${k}`} kind={k} items={changes.modified[k]} verb="Updated" />)}
        {changes.modified.recipes.length > 0 && <p className="factory-kind">Updated {changes.modified.recipes.length} recipes</p>}
        {g && (
          <p className="factory-line">
            Data completion {g.finite_overall_pct}% ({g.date})
            {g.boards_pct !== null ? ` · boards ${g.boards_pct}%` : ""}
            {g.boards_zero_firmware !== null ? ` · ${g.boards_zero_firmware} boards with no firmware yet` : ""}
            {g.top_gap ? ` · biggest gap: ${g.top_gap}` : ""}
          </p>
        )}
      </div>
    </section>
  );
}
