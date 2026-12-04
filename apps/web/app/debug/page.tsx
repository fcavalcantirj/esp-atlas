import type { Metadata } from "next";
import { connection } from "next/server";
import Link from "next/link";
import VerifyBoard from "@/components/verify/VerifyBoard";
import { fetchBootBoards } from "@/lib/api-server";
import { OG_IMAGE, SITE_NAME } from "@/lib/site";

// Prefilled in the troubleshooter's board picker when the API lists it — the
// First-Flash P0 reference board (SPEC-first-flash.md).
const DEFAULT_BOOT_BOARD_ID = "esp32-c5-devkitc-1";

// Standalone debug rail (SPEC-verify.md), reusing VerifyBoard's detect-only
// mode: no board prop, so it reads the connected chip and shows the readout
// without an esp-atlas comparison — plus the same serial monitor. The
// board-page usage (VerifyBoard with a board prop -> full match verdict)
// is unchanged.
const TITLE = "Debug — read a chip, watch its serial output";
const DESCRIPTION =
  "Connect any ESP32 over USB to read its chip and watch its serial output. Web Serial, no backend, nothing leaves your browser.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: "/debug" },
  robots: { index: false, follow: true },
  openGraph: { type: "website", siteName: SITE_NAME, title: `${TITLE} · ${SITE_NAME}`, description: DESCRIPTION, url: "/debug", images: [OG_IMAGE] },
  twitter: { card: "summary_large_image", title: `${TITLE} · ${SITE_NAME}`, description: DESCRIPTION, images: [OG_IMAGE.url] },
};

// The boot-board list is catalog data; its fetch keeps its own one-hour period (catalogCachePolicy for /boards/boot).
// With `revalidate = 3600` the empty build page was served for up to an hour after every deploy.
// Rendered at request time (connection()), never the build page: `next build` reads no catalog, and the build
// page was served to every visitor until `revalidate` expired after each deploy (2026-11-28, measured on a fresh
// deployment). Vercel's CDN caches each render per deployment (next.config.ts headers), and the catalog fetches
// keep their Data Cache entries, so this stays as fast as the old ISR page.

export default async function DebugPage() {
  await connection();
  const bootBoards = await fetchBootBoards();
  return (
    <main id="main" className="container container--narrow" tabIndex={-1}>
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link href="/">Home</Link>
        <span aria-hidden="true">›</span>
        <span aria-current="page">Debug</span>
      </nav>
      <h1>Debug</h1>
      <p className="lead">
        Connect any ESP32 over USB to read its chip and watch its serial output. Web Serial, no backend, nothing leaves your browser.
      </p>
      <VerifyBoard bootBoards={bootBoards} defaultBoardId={DEFAULT_BOOT_BOARD_ID} />
    </main>
  );
}
