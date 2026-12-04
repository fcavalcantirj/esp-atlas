import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import BoardsGallery, { type GalleryBoard } from "@/components/BoardsGallery";
import JsonLd from "@/components/JsonLd";
import { TYPE_INDEX_COPY } from "@/components/PartTypeIndex";
import { fetchAllParts, fetchAllRecipes } from "@/lib/api-server";
import { readBoardImages } from "@/lib/board-images";
import { brandLabel } from "@/lib/brand";
import { boardFirmwareCounts } from "@/lib/home-console";
import { OG_IMAGE, SITE_NAME } from "@/lib/site";
import { partTypeIndexGraph } from "@/lib/structured-data";

// /boards: the typed index behind the "Boards" breadcrumb on every board page, drawn as pictures (owner, 2026-12-04).
// Rendered at request time (connection()), never prerendered: `next build` reads no catalog (lib/api-server
// isBuildPhase), so a build-time render was the empty, noindexed index, and Vercel served it to the first
// visitor after every deploy (2026-11-28: crawlers met noindex on all four typed indexes). The catalog fetch
// keeps its Data Cache entry (next.revalidate + tags in api-server): the API is not re-read per request.

export async function generateMetadata(): Promise<Metadata> {
  await connection();
  const parts = await fetchAllParts();
  const { title, description } = TYPE_INDEX_COPY.board;
  return {
    title,
    description,
    alternates: { canonical: "/boards" },
    // A cold API must not get an empty index cached by a crawler.
    robots: parts.some((p) => p.type === "board") ? undefined : { index: false, follow: true },
    openGraph: { type: "website", siteName: SITE_NAME, title: `${title} · ${SITE_NAME}`, description, url: "/boards", images: [OG_IMAGE] },
    twitter: { card: "summary_large_image", title: `${title} · ${SITE_NAME}`, description, images: [OG_IMAGE.url] },
  };
}

export default async function Page() {
  await connection();
  const [all, recipesResult] = await Promise.all([fetchAllParts(), fetchAllRecipes()]);
  const counts = boardFirmwareCounts(recipesResult.status === "ok" ? recipesResult.data.results : []);
  const images = readBoardImages();
  const boards: GalleryBoard[] = all.filter((p) => p.type === "board").map((p) => ({
    id: p.id,
    name: p.name,
    photo: images[p.id]?.photo ?? null,
    pinout: images[p.id]?.pinout ?? null,
    brand: brandLabel(p),
    chip: p.soc_ref ?? p.module_ref,
    firmware: counts.get(p.id) ?? 0,
  })).sort((a, b) => b.firmware - a.firmware || a.name.localeCompare(b.name));
  const copy = TYPE_INDEX_COPY.board;

  return (
    <main id="main" className="container container--wide home-console" tabIndex={-1}>
      {boards.length > 0 && <JsonLd data={partTypeIndexGraph("board", copy.title, "/boards",
        all.filter((p) => p.type === "board").sort((a, b) => a.name.localeCompare(b.name)))} />}
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link href="/">Home</Link>
        <span aria-hidden="true">›</span>
        <span aria-current="page">Boards</span>
      </nav>
      <section className="board-row console-section" aria-labelledby="boards-title">
        <div className="console-section-head">
          <h1 id="boards-title" className="console-section-title">Boards</h1>
          <span className="console-section-all">
            {boards.length > 0 ? <>{boards.length} boards<span className="boards-order"> · most firmware first</span></> : "list unavailable, try again shortly"}
          </span>
        </div>
        <BoardsGallery boards={boards} />
      </section>
    </main>
  );
}
