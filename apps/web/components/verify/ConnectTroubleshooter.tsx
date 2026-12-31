"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";
import { firstFlashNotes, resolveDownloadMode, usbDriverHint, type BootBoard } from "@/lib/troubleshooter";

// Shown below a Web Serial connect error on /debug (VerifyBoard's "Read my
// board" and the serial monitor both mount it) and on the flash rail when the
// port picker closes empty (FlashAction): a short, numbered path back to
// a working connection instead of a dead-end error. Step 2's button sequence is
// board-specific and cited — resolveDownloadMode (unit-tested) decides what to
// show; this component only renders it and re-invokes the caller's own connect.
//
// The panel ALWAYS renders on a connect error — even with zero board data it
// shows the generic ESP32 sequence. The board list may arrive empty when the
// server-side fetch was cold/unreachable, so we also fetch it client-side as a
// fallback to populate the picker with per-board cited steps.
interface ConnectTroubleshooterProps {
  /** Boards that cite a download_mode (GET /api/boards/boot). Optional — fetched client-side if absent. */
  bootBoards?: BootBoard[];
  /** Board id to prefill the picker with, when present. */
  defaultBoardId?: string;
  /** Re-invokes the caller's existing connect handler — no connect logic is duplicated here. */
  onRetry: () => void;
  /** The caller's own words for what went wrong (the flash rail names the empty port picker). */
  heading?: string;
}

export default function ConnectTroubleshooter({
  bootBoards = [],
  defaultBoardId,
  onRetry,
  heading = "Couldn’t connect? Walk through this",
}: ConnectTroubleshooterProps) {
  const [boards, setBoards] = useState<BootBoard[]>(bootBoards);
  // Null means the visitor has not chosen a value yet. An explicit empty
  // selection keeps "Generic ESP32" even if a default board arrives later.
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Fallback fetch when the server-side list came back empty.
  useEffect(() => {
    if (boards.length > 0) return;
    let cancelled = false;
    fetch(`${API_BASE}/boards/boot`)
      .then((r) => (r.ok ? r.json() : []))
      .then((data) => { if (!cancelled && Array.isArray(data)) setBoards(data as BootBoard[]); })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [boards.length]);

  const effectiveSelectedId = selectedId ?? (defaultBoardId && boards.some((b) => b.id === defaultBoardId) ? defaultBoardId : "");
  const selected = boards.find((b) => b.id === effectiveSelectedId) ?? null;
  const view = resolveDownloadMode(selected);
  const notes = firstFlashNotes(selected);

  return (
    <section className="verify-troubleshooter" aria-label="Connection troubleshooter">
      <h4 className="verify-troubleshooter-heading">{heading}</h4>
      <ol className="verify-troubleshooter-steps">
        <li>
          Use a <strong>data</strong> USB cable, not a power-only one — charge-only cables have no data lines, so the board never
          shows up in the port picker.
        </li>
        <li>
          Check the <strong>USB driver</strong>. {usbDriverHint(selected)}
        </li>
        <li>
          Put the board in <strong>download / flash mode</strong>.
          <label className="verify-troubleshooter-picker">
            My board
            <select value={effectiveSelectedId} onChange={(e) => setSelectedId(e.target.value)}>
              <option value="">Generic ESP32</option>
              {boards.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </label>
          <p className="verify-troubleshooter-mode">{view.steps}</p>
          {view.note && <p className="muted verify-troubleshooter-note">{view.note}</p>}
        </li>
        <li>
          Check the board’s <strong>power jumper</strong>. Many devkits carry a current-measurement header whose jumper must be fitted —
          without it the USB bridge still shows up and the power LED still lights, but the chip itself is unpowered and answers on no
          port. Pick your board above for its cited details.
          {notes.length > 0 && (
            <ul className="verify-troubleshooter-notes">
              {notes.map((note) => (
                <li key={note} className="muted verify-troubleshooter-note">
                  {note}
                </li>
              ))}
            </ul>
          )}
        </li>
        <li>
          Try the <strong>other USB-C port</strong> — some boards have two, and often only one is wired for flashing.
        </li>
        <li>
          Close any other serial app — Arduino IDE, or an <span className="mono">esp-idf</span> monitor — that may be holding the port
          open. Only one program can own a serial port at a time.
        </li>
        <li>
          On <strong>Linux</strong>, your user needs serial access: add it to the <span className="mono">dialout</span> group (
          <span className="mono">uucp</span> on Arch) with <span className="mono">sudo usermod -aG dialout $USER</span>, then log out
          and back in.
        </li>
      </ol>
      <button type="button" className="btn btn--sm" onClick={onRetry}>
        Try again
      </button>
    </section>
  );
}
