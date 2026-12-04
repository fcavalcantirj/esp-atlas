import Link from "next/link";
import BoardPhoto, { type BoardPicture } from "@/components/home/BoardPhoto";

// The home's board row (IA-r1 job 3, "start from the board I have"): the boards with the most firmware recipes, each
// with its cited photo (or pinout, or no picture), its name and how many firmware run on it. Every tile opens the board.
export default function BoardRow({ boards, total }: { boards: (BoardPicture & { firmware: number })[]; total: number | null }) {
  if (boards.length === 0) return null;
  return (
    <section className="board-row console-section" aria-labelledby="boards-title">
      <div className="console-section-head">
        <h2 id="boards-title" className="console-section-title">By board</h2>
        <Link href="/boards" className="console-section-all">{total ? `All ${total}` : "All boards"} ›</Link>
      </div>
      <ul className="board-row-list">
        {boards.map((board) => (
          <li key={board.id}>
            <Link href={`/parts/${encodeURIComponent(board.id)}`} className="board-tile">
              <span className="board-tile-picture"><BoardPhoto board={board} /></span>
              <span className="board-tile-name">{board.name}</span>
              <span className="board-tile-count">{board.firmware} firmware</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
