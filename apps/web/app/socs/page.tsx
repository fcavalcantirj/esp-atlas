import type { Metadata } from "next";
import { connection } from "next/server";
import PartTypeIndex, { TYPE_INDEX_COPY } from "@/components/PartTypeIndex";
import { fetchAllParts } from "@/lib/api-server";
import { OG_IMAGE, SITE_NAME } from "@/lib/site";

// /socs: the typed index behind the "SoCs" breadcrumb on every soc page. Incremental
// Rendered at request time (connection()), never prerendered: `next build` reads no catalog (lib/api-server
// isBuildPhase), so a build-time render was the empty, noindexed index, and Vercel served it to the first
// visitor after every deploy (2026-11-28: crawlers met noindex on all four typed indexes). The catalog fetch
// keeps its Data Cache entry (next.revalidate + tags in api-server): the API is not re-read per request.

export async function generateMetadata(): Promise<Metadata> {
  await connection();
  const parts = await fetchAllParts();
  const { title, description } = TYPE_INDEX_COPY.soc;
  return {
    title,
    description,
    alternates: { canonical: "/socs" },
    // A cold API must not get an empty index cached by a crawler.
    robots: parts.some((p) => p.type === "soc") ? undefined : { index: false, follow: true },
    openGraph: { type: "website", siteName: SITE_NAME, title: `${title} · ${SITE_NAME}`, description, url: "/socs", images: [OG_IMAGE] },
    twitter: { card: "summary_large_image", title: `${title} · ${SITE_NAME}`, description, images: [OG_IMAGE.url] },
  };
}

export default function Page() {
  return <PartTypeIndex type="soc" />;
}
