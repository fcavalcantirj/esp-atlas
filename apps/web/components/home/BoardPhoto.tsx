import Image from "next/image";
import type { PartDetail } from "@/lib/api";

// A board's cited picture on the home (cite-or-omit): its official photo, else its official pinout, else nothing.
// Same sources and the same local Cardputer copy as components/part/BoardImage.tsx.
export interface BoardPicture {
  id: string;
  name: string;
  photo: string | null;
  pinout: string | null;
}

export function boardPicture(id: string, name: string, frontmatter: Record<string, unknown> | null | undefined): BoardPicture {
  const images = ((frontmatter ?? {}).images ?? {}) as { photo?: unknown; pinout?: unknown };
  const url = (v: unknown) => (typeof v === "string" && v ? v : null);
  return { id, name, photo: url(images.photo), pinout: url(images.pinout) };
}

/** The console's view of a board: its cited picture plus the two facts the BOARD pane shows. */
export interface ConsoleBoard extends BoardPicture {
  soc: string | null;
  flashMb: number | null;
}

export function consoleBoard(part: PartDetail): ConsoleBoard {
  return { ...boardPicture(part.id, part.name, part.frontmatter), soc: part.soc_ref ?? null, flashMb: part.flash_mb ?? null };
}

export default function BoardPhoto({ board, eager = false }: { board: BoardPicture; eager?: boolean }) {
  const src = board.photo ?? board.pinout;
  if (!src) return null;
  const alt = `${board.name} ${board.photo ? "board" : "pinout"}`;
  if (board.id === "m5cardputer" && board.photo) {
    return <Image src="/board-images/cardputer.avif" alt={alt} width={665} height={665} unoptimized className="board-photo" />;
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- external official vendor image, no next/image remote config
    <img src={src} alt={alt} className="board-photo" loading={eager ? "eager" : "lazy"} />
  );
}
