// Build step (package.json `vercel-build`, before `next build`): the sitemap's <lastmod> for every part and
// firmware page, from git history only. A page's date is the committer date of the last commit that touched its
// record (the .md in a board / module / SoC directory, or any .md in a firmware directory) or one of its recipes (data/recipes/<b>__<f>/recipe.md,
// matched by the recipe's own `board:` / `firmware:` fields). signals.json (popularity) never counts.
//
// Dates follow main's first-parent history: the committer date of the commit (or merge) that last changed the file
// on main.
//
// No clock is ever read: a date that git cannot give is omitted. Vercel clones shallow (11 commits on
// 2026-11-28) and with no `origin` remote, where `git log` dates are wrong, so a shallow clone is deepened from
// the repository's public URL (Vercel's own VERCEL_GIT_* variables); if that fails the output file is removed and
// the sitemap publishes no <lastmod> at all (fail closed).
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

/** Which committed files this step dates (exported for the repository coverage test). */
export function isRecordPath(path) {
  return PART_RE.test(path) || FIRMWARE_RE.test(path) || RECIPE_RE.test(path);
}

export const OUTPUT = resolve(dirname(fileURLToPath(import.meta.url)), "../lib/generated/data-lastmod.json");

const PART_RE = /^data\/(?:boards\/[^/]+\/[^/]+|modules\/[^/]+|socs\/[^/]+)\/[^/]+\.md$/;
const FIRMWARE_RE = /^data\/firmware\/([^/]+)\/[^/]+\.md$/;   // firmware.md and its translated readmes
const RECIPE_RE = /^data\/recipes\/[^/]+\/recipe\.md$/;
const ISO_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$/;

/** `git log --format=%x00%cI --name-only` output -> path -> committer date of the newest commit touching it. */
export function parseGitLog(text) {
  const last = new Map();
  for (const block of text.split("\0")) {
    const [date, ...paths] = block.split("\n").map((line) => line.trim()).filter(Boolean);
    if (!date) continue;
    if (!ISO_RE.test(date)) throw new Error(`git log: not a committer date: ${date}`);
    for (const path of paths) if (!last.has(path)) last.set(path, date);
  }
  return last;
}

/** Top-level plain scalars of a record's YAML frontmatter (only the keys this step reads). */
export function frontmatterFields(markdown) {
  const lines = markdown.split("\n");
  if (lines[0]?.trim() !== "---") return {};
  const out = {};
  for (const line of lines.slice(1)) {
    if (line.trim() === "---") break;
    const m = /^(id|board|firmware): ([A-Za-z0-9_.-]+)\s*$/.exec(line);
    if (m) out[m[1]] = m[2];
  }
  return out;
}

/** The later of two committer dates (each with its own UTC offset). */
export function later(a, b) {
  if (!a) return b;
  if (!b) return a;
  return Date.parse(b) > Date.parse(a) ? b : a;
}

/** records: [{ path, fields }] for every record file; lastByPath from parseGitLog. A firmware page is every .md in
 * its directory (firmware.md plus readme.<lang>.md), attributed to the id in that directory's firmware.md. */
export function entityDates(records, lastByPath) {
  const parts = {};
  const firmware = {};
  const firmwareIdByDir = new Map();
  for (const { path, fields } of records) {
    const m = FIRMWARE_RE.exec(path);
    if (m && path.endsWith("/firmware.md") && fields.id) firmwareIdByDir.set(m[1], fields.id);
  }
  for (const { path, fields } of records) {
    const date = lastByPath.get(path);
    if (!date) continue;
    const fw = FIRMWARE_RE.exec(path);
    if (PART_RE.test(path) && fields.id) parts[fields.id] = later(parts[fields.id], date);
    else if (fw) {
      const id = firmwareIdByDir.get(fw[1]);
      if (id) firmware[id] = later(firmware[id], date);
    } else if (RECIPE_RE.test(path)) {
      if (fields.board) parts[fields.board] = later(parts[fields.board], date);
      if (fields.firmware) firmware[fields.firmware] = later(firmware[fields.firmware], date);
    }
  }
  return { parts, firmware };
}

const git = (root, args) => execFileSync("git", ["-C", root, ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });

/** The repository's public clone URL from Vercel's system variables, or null off Vercel. */
export function publicCloneUrl(env) {
  const { VERCEL_GIT_PROVIDER: provider, VERCEL_GIT_REPO_OWNER: owner, VERCEL_GIT_REPO_SLUG: slug } = env;
  if (provider !== "github" || !owner || !slug) return null;
  if (!/^[A-Za-z0-9_.-]+$/.test(owner) || !/^[A-Za-z0-9_.-]+$/.test(slug)) return null;
  return `https://github.com/${owner}/${slug}.git`;
}

/** Full history or a reason it is not there. */
export function ensureFullHistory(root, env) {
  if (git(root, ["rev-parse", "--is-shallow-repository"]).trim() !== "true") return null;
  const url = publicCloneUrl(env);
  if (!url) return "shallow clone and no public clone URL to deepen it from";
  try {
    git(root, ["fetch", "--unshallow", "--quiet", "--no-tags", url, "HEAD"]);
  } catch (err) {
    return `git fetch --unshallow failed: ${err instanceof Error ? err.message.split("\n")[0] : String(err)}`;
  }
  return git(root, ["rev-parse", "--is-shallow-repository"]).trim() === "true" ? "still shallow after fetch --unshallow" : null;
}

/**
 * @param {{ cwd?: string, env?: Record<string, string | undefined>, output?: string }} [options]
 * @returns {{ written: true, head: string, parts: number, firmware: number } | { written: false, reason: string }}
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
  // Main's own line only (--first-parent), each merge listed by what it changed against main
  // (--diff-merges=first-parent): a branch that edited a record and reverted it before merging moves nothing, and a
  // kept change is dated when it reached main (review BLOCK on #2200, 2026-11-28).
  const lastByPath = parseGitLog(git(root, ["log", "--first-parent", "--diff-merges=first-parent", "--format=%x00%cI", "--name-only", "--", "data"]));
  const records = git(root, ["ls-files", "--", "data"]).split("\n")
    .filter(isRecordPath)
    .map((path) => ({ path, fields: frontmatterFields(readFileSync(join(root, path), "utf8")) }));
  const { parts, firmware } = entityDates(records, lastByPath);
  const head = git(root, ["rev-parse", "HEAD"]).trim();
  mkdirSync(dirname(output), { recursive: true });
  writeFileSync(output, JSON.stringify({ head, parts, firmware }, null, 1) + "\n");
  return { written: true, head, parts: Object.keys(parts).length, firmware: Object.keys(firmware).length };
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const result = generate();
  if (result.written) console.log(`data-lastmod: ${result.parts} parts, ${result.firmware} firmware dated from git at ${result.head}`);
  else console.warn(`data-lastmod: WARNING no lastmod file (${result.reason}); the sitemap will publish no <lastmod>`);
}
