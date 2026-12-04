// Build step (package.json `vercel-build`, after data-lastmod.mjs): "changed this week" for the site's ALIVE surface
// (docs/DARK-FACTORY.md ⑦: the site shows what the factory did). The catalog records main added, updated and removed
// in the WINDOW_DAYS before HEAD, from git history only, plus the data-completion gauge's newest row
// (docs/telemetry/data-trend.jsonl). No clock is read: the week ends at HEAD's committer date. Main's own line only
// (--first-parent, --diff-merges=first-parent), like data-lastmod. Anything git cannot give is omitted and the output
// removed (fail closed): the home and /status then show nothing for the week, never a guess.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { ensureFullHistory } from "./data-lastmod.mjs";

export const OUTPUT = resolve(dirname(fileURLToPath(import.meta.url)), "../lib/generated/changes.json");
export const WINDOW_DAYS = 7;
export const TREND = "docs/telemetry/data-trend.jsonl";

const KINDS = [
  ["boards", /^data\/boards\/[^/]+\/([^/]+)\/board\.md$/],
  ["firmware", /^data\/firmware\/([^/]+)\/firmware\.md$/],
  ["recipes", /^data\/recipes\/([^/]+)\/recipe\.md$/],
];

/** The record kind and the id its directory names; null for any other path (readmes, signals, docs). */
export function classify(path) {
  for (const [kind, re] of KINDS) {
    const m = re.exec(path);
    if (m) return { kind, id: m[1] };
  }
  return null;
}

/** The UTC instant `days` before `asOf` (an ISO date with any offset). */
export function windowStart(asOf, days = WINDOW_DAYS) {
  const t = Date.parse(asOf);
  if (Number.isNaN(t)) throw new Error(`not an ISO date: ${asOf}`);
  return new Date(t - days * 86_400_000).toISOString();
}

/** `git log --format=%x00%H%x01%cI --name-status` -> [{sha, date, status, path}], newest commit first. */
export function parseNameStatus(text) {
  const out = [];
  for (const block of text.split("\0")) {
    const lines = block.split("\n").map((l) => l.trimEnd()).filter(Boolean);
    if (!lines.length) continue;
    const [sha, date] = lines[0].split("\x01");
    if (!sha || !date) throw new Error(`git log: bad header: ${lines[0]}`);
    for (const line of lines.slice(1)) {
      const m = /^([AMD])\t(.+)$/.exec(line);
      if (m) out.push({ sha, date, status: m[1], path: m[2] });
    }
  }
  return out;
}

/** Each record path's net change over the window (entries newest first): added when an A is in the window, removed
 * when its newest status is D, otherwise modified; a record added and removed inside the window is nothing. */
export function summarize(entries) {
  const byPath = new Map();
  for (const e of entries) {
    const c = classify(e.path);
    if (!c) continue;
    const cur = byPath.get(e.path) ?? { ...c, path: e.path, added: false, deleted: e.status === "D" };
    if (e.status === "A") cur.added = true;
    byPath.set(e.path, cur);
  }
  /** @returns {{ boards: {kind: string, id: string, path: string}[], firmware: {kind: string, id: string, path: string}[], recipes: {kind: string, id: string, path: string}[] }} */
  const empty = () => ({ boards: [], firmware: [], recipes: [] });
  const added = empty();
  const modified = empty();
  const removed = { boards: 0, firmware: 0, recipes: 0 };
  for (const r of [...byPath.values()].sort((a, b) => a.path.localeCompare(b.path))) {
    if (r.deleted) {
      if (!r.added) removed[r.kind] += 1;
    } else (r.added ? added : modified)[r.kind].push({ kind: r.kind, id: r.id, path: r.path });
  }
  return { added, modified, removed };
}

/** The record's top-level `name:` (and `id:` for a board, whose directory may not be its id).
 * @returns {{ id?: string, name?: string }} */
export function recordFields(markdown) {
  const lines = markdown.split("\n");
  if (lines[0]?.trim() !== "---") return {};
  /** @type {{ id?: string, name?: string }} */
  const out = {};
  for (const line of lines.slice(1)) {
    if (line.trim() === "---") break;
    const m = /^(id|name): (.+?)\s*$/.exec(line);
    if (!m) continue;
    const raw = m[2];
    // a YAML double-quoted scalar carries escapes (\u2014, \", \\); a single-quoted one only doubles its quotes
    if (raw.startsWith('"') && raw.endsWith('"')) {
      out[m[1]] = raw.slice(1, -1).replace(/\\u([0-9a-fA-F]{4})/g, (_, h) => String.fromCharCode(parseInt(h, 16)))
        .replace(/\\(["\\/])/g, "$1");
    } else if (raw.startsWith("'") && raw.endsWith("'")) {
      out[m[1]] = raw.slice(1, -1).replace(/''/g, "'");
    } else {
      out[m[1]] = raw;
    }
  }
  return out;
}

/** The gauge's newest row from data-trend.jsonl, reduced to what the site shows; null when absent or unreadable. */
export function latestGauge(text) {
  const line = String(text ?? "").split("\n").map((l) => l.trim()).filter(Boolean).at(-1);
  if (!line) return null;
  try {
    const d = JSON.parse(line);
    const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
    if (typeof d.date !== "string" || num(d.finite_overall_pct) === null) return null;
    return {
      date: d.date,
      finite_overall_pct: d.finite_overall_pct,
      boards_pct: num(d.boards_pct),
      boards_zero_firmware: num(d.boards_zero_firmware),
      top_gap: typeof d.top_gap === "string" ? d.top_gap : null,
    };
  } catch {
    return null;
  }
}

const git = (root, args) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });

function named(root, set) {
  const fill = (r) => {
    let name = r.kind === "recipes" ? r.id.replace("__", " × ") : r.id;
    let id = r.id;
    const file = join(root, r.path);
    if (existsSync(file)) {
      const f = recordFields(readFileSync(file, "utf8"));
      if (f.name) name = f.name;
      if (r.kind === "boards" && f.id) id = f.id;
    }
    return { id, name };
  };
  return { boards: set.boards.map(fill), firmware: set.firmware.map(fill), recipes: set.recipes.map(fill) };
}

/**
 * @param {{ cwd?: string, env?: Record<string, string | undefined>, output?: string }} [options]
 * @returns {{ written: true, head: string, as_of: string, added: number, modified: number } | { written: false, reason: string }}
 */
export function generate({ cwd = process.cwd(), env = process.env, output = OUTPUT } = {}) {
  let root;
  try {
    root = git(cwd, ["rev-parse", "--show-toplevel"]).trim();
  } catch {
    rmSync(output, { force: true });
    return { written: false, reason: "not a git checkout" };
  }
  const missing = ensureFullHistory(root, env);
  if (missing) {
    rmSync(output, { force: true });
    return { written: false, reason: missing };
  }
  const head = git(root, ["rev-parse", "HEAD"]).trim();
  const asOf = git(root, ["log", "-1", "--format=%cI", "HEAD"]).trim();
  const since = windowStart(asOf);
  const entries = parseNameStatus(git(root, ["log", "--first-parent", "--diff-merges=first-parent", "--no-renames",
    "--format=%x00%H%x01%cI", "--name-status", `--since=${since}`, "--", "data"]));
  const sum = summarize(entries);
  const trend = join(root, TREND);
  const gauge = existsSync(trend) ? latestGauge(readFileSync(trend, "utf8")) : null;
  const doc = { head, as_of: asOf, since, window_days: WINDOW_DAYS, added: named(root, sum.added),
    modified: named(root, sum.modified), removed: sum.removed, gauge };
  mkdirSync(dirname(output), { recursive: true });
  writeFileSync(output, JSON.stringify(doc, null, 1) + "\n");
  const count = (s) => s.boards.length + s.firmware.length + s.recipes.length;
  return { written: true, head, as_of: asOf, added: count(doc.added), modified: count(doc.modified) };
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const result = generate();
  if (result.written) console.log(`changes-this-week: +${result.added} added, ${result.modified} updated in the ${WINDOW_DAYS} days to ${result.as_of} (${result.head.slice(0, 8)})`);
  else console.warn(`changes-this-week: WARNING no changes file (${result.reason}); the site shows nothing for the week`);
}
