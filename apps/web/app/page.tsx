import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import FirmwareGrid from "@/components/FirmwareGrid";
import HomeView from "@/components/HomeView";
import JsonLd from "@/components/JsonLd";
import BoardRow from "@/components/home/BoardRow";
import { boardPicture, consoleBoard, type ConsoleBoard } from "@/components/home/BoardPhoto";
import FlashConsole, { type ConsoleState } from "@/components/home/FlashConsole";
import type { FirmwareExample } from "@/lib/api";
import {
  fetchAllParts, fetchAllRecipes, fetchExamples, fetchFacets, fetchFirmware, fetchPartDetail, fetchStatus,
} from "@/lib/api-server";
import { handoffFor, UNKNOWN_HANDOFF } from "@/lib/esp-web-tools";
import { boardChoices, boardFirmwareCounts, defaultPair, parseNewest, railFirmware, topBoards } from "@/lib/home-console";
import { orderHomeFirmware, readHomeOrder } from "@/lib/home-order";
import { homeGraph } from "@/lib/structured-data";

// The home, an information-architecture redesign (docs/handovers/2026-12-01-home-revamp/IA-r1.md; the owner chose the
// "Bold" Flash Console, 2026-12-03). Three jobs, one section each, and nothing on top:
//   1. the flash console: run firmware X on board Y (the pre-filled pair comes from the records, lib/home-console.ts);
//   2. the firmware roll: the 12 most-wanted firmware (home-order.json, unchanged);
//   3. by board: the boards with the most firmware, with their cited pictures.
// What left the home is one link away: the shelves (/firmware), the spec wizard (/wizard), chips (/socs), brands (/brands).
// Rendered at request time (connection()), never the build page; every catalog fetch keeps its Data Cache entry, and a
// cold API degrades section by section, never by throwing.
export const metadata: Metadata = {
  alternates: { canonical: "/" },
};

const CONSOLE_BOARDS = 6;
const ROW_BOARDS = 6;

export default async function Home() {
  await connection();
  const [examples, facets, parts, recipesResult, status] = await Promise.all([
    fetchExamples(), fetchFacets(), fetchAllParts(), fetchAllRecipes(), fetchStatus(),
  ]);
  const exampleList = examples.status === "ok" ? examples.data.results : [];
  const firmwareExamples = exampleList.filter((e): e is FirmwareExample => e.kind === "firmware");
  const recipes = recipesResult.status === "ok" ? recipesResult.data.results : [];
  const cards = orderHomeFirmware(exampleList, readHomeOrder());
  const counts = boardFirmwareCounts(recipes);
  const boardNames = Object.fromEntries(parts.filter((p) => p.type === "board").map((p) => [p.id, p.name]));
  const boardTotal = facets.status === "ok" ? facets.data.type.find((f) => f.value === "board")?.count ?? null : null;

  // The console's pre-filled pair and the boards it steps through before anyone touches it.
  const pair = defaultPair(cards.map((c) => c.example.firmware), recipes, counts);
  let initial: ConsoleState | null = null;
  if (pair) {
    const choices = boardChoices(recipes.filter((r) => r.firmware === pair.firmware), counts);
    const order = [pair.board, ...choices.map((r) => r.board).filter((b) => b !== pair.board)].slice(0, CONSOLE_BOARDS);
    const [record, ...details] = await Promise.all([fetchFirmware(pair.firmware), ...order.map((id) => fetchPartDetail(id))]);
    const boards: ConsoleBoard[] = details.flatMap((d) => (d.status === "ok" ? [consoleBoard(d.data)] : []));
    if (boards[0]?.id === pair.board) {
      initial = { firmware: pair.firmware, recipes: recipes.filter((r) => r.firmware === pair.firmware), boards,
        handoff: record.status === "ok" ? handoffFor(record.data) : UNKNOWN_HANDOFF };
    }
  }

  // By board: the boards with the most firmware, each with its cited picture (or none).
  const rowIds = topBoards(counts, ROW_BOARDS);
  const rowDetails = await Promise.all(rowIds.map((id) => fetchPartDetail(id)));
  const rowBoards = rowIds.flatMap((id, i) => {
    const d = rowDetails[i];
    const name = boardNames[id] ?? (d.status === "ok" ? d.data.name : id);
    return [{ ...boardPicture(id, name, d.status === "ok" ? d.data.frontmatter : null), firmware: counts.get(id) ?? 0 }];
  });

  return (
    <main id="main" className="container container--wide home-console" tabIndex={-1}>
      <JsonLd data={homeGraph()} />
      <FlashConsole
        firmware={cards.map((c) => c.example)}
        initial={initial}
        firmwareCounts={Object.fromEntries(counts)}
        boardNames={boardNames}
        live={{
          firmware: firmwareExamples.length,
          boards: boardTotal,
          recipes: recipes.length,
          newest: status.status === "ok" ? parseNewest(status.data) : null,
        }}
      />
      <FirmwareGrid cards={cards} rails={[...railFirmware(recipes)]} total={firmwareExamples.length} />
      <BoardRow boards={rowBoards} total={boardTotal} />
      {/* The console's typing mode (IA-r1): a question typed here is answered on the home, under the comp's sections. */}
      <section className="home-ask console-section" aria-labelledby="ask-title">
        <div className="console-section-head"><h2 id="ask-title" className="console-section-title">Ask</h2></div>
        <div className="home-ask-body"><HomeView /></div>
      </section>
      <nav className="home-more" aria-label="More ways in">
        <Link href="/wizard">Wizard</Link>
        <Link href="/compare">Compare</Link>
        <Link href="/atlas">Atlas</Link>
        <Link href="/socs">Chips</Link>
        <Link href="/brands">Brands</Link>
        <Link href="/how-we-work">How we work</Link>
      </nav>
    </main>
  );
}
