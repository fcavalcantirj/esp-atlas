import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import BrowseSection, { type BrowseItem } from "@/components/BrowseSection";
import FirmwareGrid from "@/components/FirmwareGrid";
import HomeView from "@/components/HomeView";
import JsonLd from "@/components/JsonLd";
import { fetchAllParts, fetchExamples, fetchFacets, fetchFirmwareList } from "@/lib/api-server";
import { boardsLabel, compactCount, repositorySnapshot } from "@/lib/format";
import { orderHomeFirmware, readHomeOrder } from "@/lib/home-order";
import { selectPopularFirmware } from "@/lib/popular-firmware";

import { homeGraph } from "@/lib/structured-data";

// The example chips and the browse links below the wizard are rendered from the API's examples, facets
// (counts) and part list (names), all cached underneath. Nothing here throws: a cold API degrades to
// "no browse links".
// Rendered at request time (connection()), never the build page: `next build` reads no catalog, and the build
// page was served to every visitor until `revalidate` expired after each deploy (2026-11-28, measured on a fresh
// deployment). Vercel's CDN caches each render per deployment (next.config.ts headers), and the catalog fetches
// keep their Data Cache entries, so this stays as fast as the old ISR page.

export const metadata: Metadata = {
  alternates: { canonical: "/" },
};

function pluralParts(n: number, where: string): string {
  return `${n} ${n === 1 ? "part" : "parts"} ${where}`;
}

export default async function Home() {
  await connection();
  const [facets, parts, examples, firmwareResult] = await Promise.all([
    fetchFacets(),
    fetchAllParts(),
    fetchExamples(),
    fetchFirmwareList(),
  ]);

  // /facets.soc_ref is the core's count per chip (the chip's own record and its
  // modules included — hence "parts", never "boards"), already sorted by count;
  // the part list supplies the display name for each id.
  const socName = new Map(parts.filter((p) => p.type === "soc").map((p) => [p.id, p.name]));
  const chips: BrowseItem[] =
    facets.status === "ok"
      ? facets.data.soc_ref
          .filter((f) => socName.has(f.value))
          .map((f) => ({
            href: `/parts/${encodeURIComponent(f.value)}`,
            name: socName.get(f.value)!,
            note: pluralParts(f.count, "on this chip"),
            partId: f.value,
            partType: "soc",
          }))
      : [];

  // /facets.vendor_or_brand → the brand hubs (F5); counts are the core's.
  const brands: BrowseItem[] =
    facets.status === "ok"
      ? facets.data.vendor_or_brand.map((f) => ({
          href: `/brands/${encodeURIComponent(f.value)}`,
          name: f.display_name,
          note: pluralParts(f.count, "from this brand"),
          partId: f.value,
          partType: "brand",
        }))
      : [];

  const exampleList = examples.status === "ok" ? examples.data.results : [];
  // The home revamp (2026-12-03): each firmware is listed once near the top. The grid's twelve leave the shelf and
  // the popular list below (owner via the validator: keep the popular list, exclude only the grid's ids).
  const homeCards = orderHomeFirmware(exampleList, readHomeOrder());
  const gridIds = homeCards.map((card) => card.example.firmware);
  const inGrid = new Set(gridIds);

  // Above-the-fold passive discovery for the home visitor who never types
  // into HomeView's search box: the API's own firmware list, ranked by cited
  // popularity (never fabricated -- selectPopularFirmware excludes anything
  // with no stars and no boards signal). A cold/empty fetch degrades to no
  // shelf, same idiom as the chip/brand sections below.
  const popularFirmware: BrowseItem[] =
    firmwareResult.status === "ok"
      ? selectPopularFirmware(firmwareResult.data.results.filter((fw) => !inGrid.has(fw.id))).map((fw) => {
          const stars = fw.popularity?.stars;
          const boards = boardsLabel(fw.boards);
          const starsNote = stars != null && stars > 0 ? `★ ${compactCount(stars)}` : null;
          return {
            href: `/firmware/${encodeURIComponent(fw.id)}`,
            name: fw.name,
            note: [starsNote, boards, starsNote && fw.popularity ? repositorySnapshot(fw.popularity) : null].filter(Boolean).join(" · "),
            partId: fw.id,
            partType: "firmware",
          };
        })
      : [];

  return (
    <main id="main" className="container container--wide" tabIndex={-1}>
      <JsonLd data={homeGraph()} />
      {/* The first screen (site-360 leftovers S2b, owner 2026-11-29): a one-line headline, then the most-wanted
          firmware as cards with their own marks; the search line, the standfirst and the shelves follow. */}
      <div className="home-intro home-intro--grid">
        <h1 id="home-title">Run a firmware on your ESP32</h1>
      </div>
      <FirmwareGrid cards={homeCards} labelledBy="home-title" />
      <HomeView examples={exampleList} exclude={gridIds} />
      <div className="home-standfirst">
        <p>
          Every ESP32 SoC, module and dev board in one place, every spec cited to an official datasheet. Say what you
          want to build or run and get the parts that fit — nothing guessed, nothing invented.{" "}
          <Link href="/atlas">The interactive atlas</Link>
        </p>
      </div>
      <BrowseSection
        id="browse-firmware"
        title="Popular firmware"
        hint="The most-starred flashable projects in the atlas, with the boards they have recipes for, each labelled by trust tier."
        items={popularFirmware}
        origin="popular_firmware"
      />
      <BrowseSection
        id="browse-chip"
        title="Browse by chip"
        hint="Every SoC in the atlas, with the modules and boards built on it."
        items={chips}
        origin="browse"
      />
      <BrowseSection
        id="browse-brand"
        title="Browse by brand"
        hint="Every vendor and brand in the atlas, with the boards and modules they make."
        items={brands}
        origin="brand"
      />
    </main>
  );
}
