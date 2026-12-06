"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import FirmwareMark from "@/components/FirmwareMark";
import FlashAction from "@/components/flash/FlashAction";
import BoardPhoto, { consoleBoard, type ConsoleBoard } from "@/components/home/BoardPhoto";
import { getFirmware, getPart, getRecipesForFirmware, type FirmwareExample, type Recipe } from "@/lib/api";
import { handoffFor, type FlashHandoff } from "@/lib/esp-web-tools";
import { inBrowserRail } from "@/lib/flash-rail";
import { compactCount, flashMethodLabel } from "@/lib/format";
import { boardChoices } from "@/lib/home-console";

// The home's flash console (IA-r1 job 1, "run this firmware on my board"; the owner's "Bold" Flash Console, 2026-12-03).
// Nothing sits above it. A sentence with two pickers (the page's h1), then the path FIRMWARE → RECIPE → BOARD drawn from
// the records, then the same flash control the firmware pages use (FlashAction). Motion reports state only: the dots run
// while the chosen pair has a recipe, the wheel turns while a request is in flight, and the board steps through the
// pre-loaded boards until the visitor touches the console. prefers-reduced-motion stops all of it.
export interface ConsoleState {
  firmware: string;
  recipes: Recipe[];
  boards: ConsoleBoard[];
  handoff: FlashHandoff;
}
export interface ConsoleLive {
  firmware: number;
  boards: number | null;
  recipes: number;
  newest: { id: string; verified: string } | null;
  /** This week's catalog changes from git at build (lib/changes.ts); null when the build had no history. */
  week?: { added: number; updated: number } | null;
}

const nameOf = (e: FirmwareExample | undefined, id: string) => e?.name || e?.label.replace(/^Run /, "") || id;
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

function Check() {
  return <svg className="console-check" viewBox="0 0 12 12" width="11" height="11" aria-hidden="true"><path d="m2 6.5 2.6 2.5L10 3" fill="none" stroke="currentColor" strokeWidth="1.6" /></svg>;
}

function Wheel({ busy }: { busy: boolean }) {
  // Twelve asterisks on a ring: the reference's ASCII wheel, turning only while a request is in flight.
  return (
    <svg className={`console-wheel${busy ? " is-busy" : ""}`} viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
      {Array.from({ length: 12 }, (_, i) => {
        const a = (i / 12) * 2 * Math.PI;
        return <text key={i} x={(12 + 9 * Math.cos(a)).toFixed(2)} y={(12 + 9 * Math.sin(a) + 2.5).toFixed(2)} fontSize="7" textAnchor="middle" opacity={0.3 + (i / 12) * 0.7}>*</text>;
      })}
    </svg>
  );
}

export default function FlashConsole({ firmware, initial, firmwareCounts, boardNames, live }: {
  firmware: FirmwareExample[];
  initial: ConsoleState | null;
  firmwareCounts: Record<string, number>;
  boardNames: Record<string, string>;
  live: ConsoleLive;
}) {
  const counts = useMemo(() => new Map(Object.entries(firmwareCounts)), [firmwareCounts]);
  const [state, setState] = useState<ConsoleState | null>(initial);
  const [boardId, setBoardId] = useState<string | null>(initial?.boards[0]?.id ?? null);
  const [cache, setCache] = useState<Map<string, ConsoleBoard>>(() => new Map((initial?.boards ?? []).map((b) => [b.id, b])));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);

  const choices = useMemo(() => (state ? boardChoices(state.recipes, counts) : []), [state, counts]);
  const recipe = choices.find((r) => r.board === boardId) ?? null;
  const board = boardId ? cache.get(boardId) ?? null : null;
  const example = state ? firmware.find((f) => f.firmware === state.firmware) : undefined;
  const fwName = state ? nameOf(example, state.firmware) : "";
  const boardName = boardId ? boardNames[boardId] ?? board?.name ?? boardId : "";

  // Until the visitor touches the console, the board steps through the boards already loaded (real recipes only).
  useEffect(() => {
    const cycle = (initial?.boards ?? []).map((b) => b.id).filter((id) => choices.some((r) => r.board === id));
    if (touched || cycle.length < 2 || state?.firmware !== initial?.firmware) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => {
      setBoardId((current) => cycle[(cycle.indexOf(current ?? "") + 1) % cycle.length]);
    }, 4000);
    return () => window.clearInterval(timer);
  }, [touched, choices, initial, state?.firmware]);

  async function loadBoard(id: string) {
    if (cache.has(id)) return;
    const part = consoleBoard(await getPart(id));
    setCache((prev) => new Map(prev).set(id, part));
  }

  async function chooseFirmware(id: string) {
    setBusy(true);
    setError(null);
    try {
      const [recipes, record] = await Promise.all([getRecipesForFirmware(id), getFirmware(id)]);
      const next = boardChoices(recipes.results, counts);
      if (next[0]) await loadBoard(next[0].board);
      setState({ firmware: id, recipes: recipes.results, boards: [], handoff: handoffFor(record) });
      setBoardId(next[0]?.board ?? null);
    } catch {
      setError(`Couldn't load the boards for ${nameOf(firmware.find((f) => f.firmware === id), id)}.`);
    } finally {
      setBusy(false);
    }
  }

  async function chooseBoard(id: string) {
    setBusy(true);
    setError(null);
    try {
      await loadBoard(id);
      setBoardId(id);
    } catch {
      setError(`Couldn't load ${boardNames[id] ?? id}.`);
    } finally {
      setBusy(false);
    }
  }

  const live_ = recipe !== null;
  const facts = board ? [board.soc?.toUpperCase(), board.flashMb ? `${board.flashMb} MB flash` : null].filter(Boolean).join(" · ") : "";
  const method = recipe ? flashMethodLabel(recipe.flash?.method) : null;
  const inBrowser = recipe ? inBrowserRail(recipe, "closed") : false;
  // "Bruce's web flasher" when the method is the project's own flasher and the record cites one; the records' words otherwise.
  const flashWords = !recipe ? null : inBrowser ? "in this browser"
    : method === "web flasher" && state?.handoff.flasherUrls.length ? `${fwName}'s web flasher` : method;
  const buttonTitle = inBrowser ? `Flash ${fwName} in the browser` : flashWords ? `Flash with ${flashWords}` : `Flash ${fwName}`;

  return (
    <section className="flash-console" aria-labelledby="home-title"
      onPointerDownCapture={() => setTouched(true)} onKeyDownCapture={() => setTouched(true)}>
      <div className="console-titlebar" aria-hidden="true">
        <span className="console-titlebar-label">esp/atlas · flash</span>
      </div>

      <div className="console-head">
        {state ? (
          <h1 id="home-title" className="console-sentence">
            <span className="console-word">Run</span>{" "}
            <span className="console-bracket" aria-hidden="true">[</span>
            <span className="console-slot">
              <select aria-label="Firmware" value={state.firmware} disabled={busy}
                onChange={(e) => void chooseFirmware(e.target.value)}>
                {firmware.map((f) => <option key={f.firmware} value={f.firmware}>{nameOf(f, f.firmware)}</option>)}
              </select>
              <span className="console-caret" aria-hidden="true">▼</span>
            </span>
            <span className="console-bracket" aria-hidden="true">]</span>{" "}
            <span className="console-word">on</span>{" "}
            <span className="console-bracket" aria-hidden="true">[</span>
            <span className="console-slot console-slot--board">
              <select aria-label="Board" value={boardId ?? ""} disabled={busy || choices.length === 0}
                onChange={(e) => void chooseBoard(e.target.value)}>
                {choices.map((r) => <option key={r.board} value={r.board}>{boardNames[r.board] ?? r.board}</option>)}
              </select>
              <span className="console-caret" aria-hidden="true">▼</span>
            </span>
            <span className="console-bracket" aria-hidden="true">]</span>
          </h1>
        ) : (
          <h1 id="home-title" className="console-sentence">Run a firmware on your ESP32</h1>
        )}
        <Wheel busy={busy} />
      </div>

      {state && (
        <div className="console-path" aria-live="polite">
          <div className="console-col console-col--firmware">
            <h2 className="console-pane-title">Firmware</h2>
            <Link href={`/firmware/${encodeURIComponent(state.firmware)}`} className="console-fw">
              <FirmwareMark name={fwName} logo={example?.logo} className="console-mark" sizes="128px" />
              {/* Segments, not a sentence: the " · " between them is drawn by CSS (app/home.css), so a phone's wrap
                  never leaves a dot dangling at a line's end. */}
              <span className="console-fw-text">
                <span className="console-fw-line">
                  <span className="console-fw-seg">{fwName}</span>
                  {example?.stars ? <span className="console-fw-seg">★ {compactCount(example.stars)}</span> : null}
                </span>
                <span className="console-fw-line">
                  <span className="console-fw-seg">runs on {plural(choices.length, "board", "boards")}</span>
                </span>
              </span>
            </Link>
          </div>
          <span className={`console-link${live_ ? " is-live" : ""}`} aria-hidden="true"><i /></span>
          <div className="console-col console-col--recipe">
            <h2 className="console-pane-title">Recipe</h2>
            <div className="console-recipe">
              {recipe ? (
                <>
                  <p className={`console-status console-status--${recipe.status}`}>
                    {recipe.status === "known-good" && <Check />}{recipe.status}
                  </p>
                  <p className="console-recipe-line">{flashWords ? `flash: ${flashWords}` : "no flash method recorded"}</p>
                </>
              ) : <p className="console-recipe-line">No recipe recorded for this pair.</p>}
            </div>
          </div>
          <span className={`console-link${live_ ? " is-live" : ""}`} aria-hidden="true"><i /></span>
          <div className="console-col console-col--board">
            <h2 className="console-pane-title">Board</h2>
            <Link href={`/parts/${encodeURIComponent(boardId ?? "")}`} className="console-board">
              {board && <span className="console-board-picture"><BoardPhoto board={board} eager /></span>}
              <ul className="console-leaders">
                <li className="console-leader--wide">{boardName}{board?.soc ? ` · ${board.soc.toUpperCase()}` : ""}</li>
                {board?.soc && <li className="console-leader--narrow">{board.soc.toUpperCase()}</li>}
                {board?.flashMb ? <li>{board.flashMb} MB flash</li> : null}
                {recipe && <li className="console-leader--narrow">{recipe.status.toUpperCase()}</li>}
              </ul>
              <span className="console-board-caption">{[boardName, facts].filter(Boolean).join(" · ")}</span>
            </Link>
          </div>
        </div>
      )}

      {state && recipe && (
        <div className="console-action">
          <FlashAction key={recipe.id} recipe={recipe} targetName={`${fwName} on ${boardName}`} boardName={boardName}
            firmwareName={fwName} handoff={state.handoff} summaryTitle={`${buttonTitle}${inBrowser ? "" : " ↗"}`} />
          <Link href={`/firmware/${encodeURIComponent(state.firmware)}#recipe-${encodeURIComponent(recipe.id)}`}
            className="console-open-recipe">open recipe ›</Link>
        </div>
      )}
      {error && <p className="console-error" role="alert">{error}</p>}

      <p className="console-live">
        <span>{plural(live.firmware, "FIRMWARE", "FIRMWARE")}</span>
        {live.boards ? <span>{plural(live.boards, "BOARD", "BOARDS")}</span> : null}
        <span>{plural(live.recipes, "RECIPE", "RECIPES")}</span>
        {live.newest && <span className="console-live-newest">newest: {live.newest.id} · verified {live.newest.verified}</span>}
        {live.week && live.week.added + live.week.updated > 0 && (
          <span><Link href="/status#factory">this week +{live.week.added} · {live.week.updated} updated</Link></span>
        )}
      </p>

    </section>
  );
}
