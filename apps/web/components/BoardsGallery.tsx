"use client";

import Link from "next/link";
import { useState } from "react";
import BoardPhoto, { type BoardPicture } from "@/components/home/BoardPhoto";

// /boards as pictures (owner, 2026-12-04: "a boring long list, no images, so load more"): every board as a tile with
// its cited picture, brand · chip and how many firmware run on it, most firmware first. All tiles are in the HTML (the
// index stays crawlable); "Load more" only reveals the next batch.
export interface GalleryBoard extends BoardPicture {
  brand: string;
  chip: string | null;
  firmware: number;
}

export const GALLERY_STEP = 24;

export default function BoardsGallery({ boards }: { boards: GalleryBoard[] }) {
  const [shown, setShown] = useState(GALLERY_STEP);
  const left = boards.length - shown;
  return (
    <>
      <ul className="board-row-list boards-gallery">
        {boards.map((board, i) => (
          <li key={board.id} hidden={i >= shown}>
            <Link href={`/parts/${encodeURIComponent(board.id)}`} className="board-tile">
              <span className="board-tile-picture">
                {board.photo || board.pinout ? <BoardPhoto board={board} /> : (
                  <span className="board-tile-chip" aria-hidden="true">{board.chip?.toUpperCase() ?? "ESP32"}</span>
                )}
              </span>
              <span className="board-tile-name">{board.name}</span>
              <span className="board-tile-count">{[board.brand, board.chip].filter(Boolean).join(" · ")}</span>
              {board.firmware > 0 && <span className="board-tile-count">{board.firmware} firmware</span>}
            </Link>
          </li>
        ))}
      </ul>
      {left > 0 && (
        <div className="boards-more">
          <button type="button" className="boards-more-button" onClick={() => setShown((n) => n + GALLERY_STEP)}>
            Load more <span className="boards-more-left">· {left} left</span>
          </button>
        </div>
      )}
    </>
  );
}
