"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type ReactNode } from "react";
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
        return <text key={i} x={12 + 9 * Math.cos(a)} y={12 + 9 * Math.sin(a) + 2.5} fontSize="7" textAnchor="middle" opacity={0.3 + (i / 12) * 0.7}>*</text>;
      })}
    </svg>
  );
}

export default function FlashConsole({ firmware, initial, firmwareCounts, boardNames, live, children }: {
  firmware: FirmwareExample[];
  initial: ConsoleState | null;
  firmwareCounts: Record<string, number>;
  boardNames: Record<string, string>;
  live: ConsoleLive;
  children: ReactNode;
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

  return (
    <section className="flash-console" aria-labelledby="home-title"
      onPointerDownCapture={() => setTouched(true)} onKeyDownCapture={() => setTouched(true)}>
      <div className="console-titlebar" aria-hidden="true">
        <span className="console-titlebar-label">esp/atlas · flash</span>
        <Wheel busy={busy} />
      </div>

      {state ? (
        <h1 id="home-title" className="console-sentence">
          <span className="console-word">Run</span>{" "}
          <span className="console-slot">
            <select aria-label="Firmware" value={state.firmware} disabled={busy}
              onChange={(e) => void chooseFirmware(e.target.value)}>
              {firmware.map((f) => <option key={f.firmware} value={f.firmware}>{nameOf(f, f.firmware)}</option>)}
            </select>
          </span>{" "}
          <span className="console-word">on</span>{" "}
          <span className="console-slot console-slot--board">
            <select aria-label="Board" value={boardId ?? ""} disabled={busy || choices.length === 0}
              onChange={(e) => void chooseBoard(e.target.value)}>
              {choices.map((r) => <option key={r.board} value={r.board}>{boardNames[r.board] ?? r.board}</option>)}
            </select>
          </span>
        </h1>
      ) : (
        <h1 id="home-title" className="console-sentence">Run a firmware on your ESP32</h1>
      )}

      {state && (
        <div className="console-path" aria-live="polite">
          <article className="console-pane console-pane--firmware">
            <h2 className="console-pane-title">Firmware</h2>
            <FirmwareMark name={fwName} logo={example?.logo} className="console-mark" sizes="64px" />
            <p className="console-pane-name">{fwName}</p>
            <p className="console-pane-meta">
              {example?.stars ? <>★ {compactCount(example.stars)} · </> : null}runs on {plural(choices.length, "board", "boards")}
            </p>
            <Link href={`/firmware/${encodeURIComponent(state.firmware)}`} className="console-pane-link">firmware page ›</Link>
          </article>
          <span className={`console-link${live_ ? " is-live" : ""}`} aria-hidden="true"><i /><i /></span>
          <article className="console-pane console-pane--recipe">
            <h2 className="console-pane-title">Recipe</h2>
            {recipe ? (
              <>
                <p className={`console-status console-status--${recipe.status}`}>
                  {recipe.status === "known-good" && <Check />}{recipe.status}
                </p>
                <p className="console-pane-meta">
                  {inBrowserRail(recipe, "closed") ? "flashes in the browser"
                    : flashMethodLabel(recipe.flash?.method) ? `flash: ${flashMethodLabel(recipe.flash?.method)}` : "no flash method recorded"}
                </p>
              </>
            ) : <p className="console-pane-meta">No recipe recorded for this pair.</p>}
          </article>
          <span className={`console-link${live_ ? " is-live" : ""}`} aria-hidden="true"><i /><i /></span>
          <article className="console-pane console-pane--board">
            <h2 className="console-pane-title">Board</h2>
            {board && <span className="console-board-picture"><BoardPhoto board={board} eager /></span>}
            <p className="console-pane-name">{boardName}</p>
            {facts && <p className="console-pane-meta">{facts}</p>}
            {boardId && <Link href={`/parts/${encodeURIComponent(boardId)}`} className="console-pane-link">specs ›</Link>}
          </article>
        </div>
      )}

      {state && recipe && (
        <div className="console-action">
          <FlashAction key={recipe.id} recipe={recipe} targetName={`${fwName} on ${boardName}`} boardName={boardName}
            firmwareName={fwName} handoff={state.handoff} />
        </div>
      )}
      {error && <p className="console-error" role="alert">{error}</p>}

      <p className="console-live">
        <span>{plural(live.firmware, "FIRMWARE", "FIRMWARE")}</span>
        {live.boards ? <span>{plural(live.boards, "BOARD", "BOARDS")}</span> : null}
        <span>{plural(live.recipes, "RECIPE", "RECIPES")}</span>
        {live.newest && <span>newest: {live.newest.id} · verified {live.newest.verified}</span>}
      </p>

      <div className="console-ask">{children}</div>
    </section>
  );
}
