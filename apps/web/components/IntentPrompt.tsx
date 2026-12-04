"use client";

import { useState } from "react";

// The soft entry (SPEC-home-explorer §2, block 2). Phase 1 — what this is —
// routes the typed intent straight into free-text search over the catalogue.
// Phase 2 will send it to Groq to parse into structured filters (the Newcomer
// Wizard), which is gated on the intent->filters contract (SPEC-INDEX G4); the
// input contract here does not change when that lands.
export default function IntentPrompt({
  onSubmit,
  loading,
  compact = false,
}: {
  onSubmit: (text: string) => void;
  loading: boolean;
  /** One search line under the home's firmware grid (site-360 leftovers S2): the label stays the input's accessible name. */
  compact?: boolean;
}) {
  const [text, setText] = useState("");
  const trimmed = text.trim();

  return (
    <form
      className={compact ? "intent-prompt intent-prompt--compact" : "intent-prompt"}
      onSubmit={(event) => {
        event.preventDefault();
        if (trimmed && !loading) onSubmit(trimmed);
      }}
    >
      <label className={compact ? "sr-only" : "intent-prompt-label"} htmlFor="intent-input">
        Tell me what you want to build or run…
      </label>
      <div className="intent-prompt-row">
        <input
          id="intent-input"
          className="intent-prompt-input"
          type="search"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="a badge with a screen · run Marauder · host a web UI"
          autoComplete="off"
        />
        <button type="submit" className="btn btn--primary" disabled={loading || !trimmed}>
          {loading ? "Searching…" : "Go"}
        </button>
      </div>
      {!compact && <p className="intent-prompt-hint">…or tap an idea below.</p>}
    </form>
  );
}
