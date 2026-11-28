import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { entityDates, frontmatterFields, generate, isRecordPath, later, parseGitLog, publicCloneUrl } from "../scripts/data-lastmod.mjs";
import { lastModifiedEntry, latestDate, parseDataLastmod, readDataLastmod } from "./sitemap-lastmod.ts";
import { catalogRoutes } from "./sitemap-routes.ts";

// The sitemap's <lastmod> is the git committer date of the last commit touching a page's record or recipes,
// written at build (scripts/data-lastmod.mjs) and read at request time. Never a clock; unknown = omitted.

test("parseGitLog keeps each path's newest committer date (git log lists newest first)", () => {
  const log = "\0" + "2026-11-28T08:00:00-03:00\n\ndata/a.md\ndata/b.md\n" + "\0" + "2026-11-01T10:00:00Z\n\ndata/a.md\ndata/c.md\n";
  assert.deepEqual(Object.fromEntries(parseGitLog(log)), {
    "data/a.md": "2026-11-28T08:00:00-03:00",
    "data/b.md": "2026-11-28T08:00:00-03:00",
    "data/c.md": "2026-11-01T10:00:00Z",
  });
  assert.throws(() => parseGitLog("\0yesterday\n\ndata/a.md\n"));
});

test("frontmatterFields reads only top-level frontmatter scalars", () => {
  const md = "---\nid: wled\ntype: recipe\nboard: esp32-devkitc\nfirmware: wled\nflash:\n  board: nested-ignored\n---\nboard: body-ignored\n";
  assert.deepEqual(frontmatterFields(md), { id: "wled", board: "esp32-devkitc", firmware: "wled" });
  assert.deepEqual(frontmatterFields("no frontmatter\nid: x\n"), {});
});

test("later compares instants across UTC offsets", () => {
  assert.equal(later("2026-11-26T16:03:27-03:00", "2026-11-26T18:00:00Z"), "2026-11-26T16:03:27-03:00");
  assert.equal(later("2026-11-26T23:00:00-03:00", "2026-11-27T01:00:00Z"), "2026-11-26T23:00:00-03:00");
  assert.equal(later(undefined, "2026-11-01T00:00:00Z"), "2026-11-01T00:00:00Z");
});

test("entityDates: a recipe dates both its board and its firmware, a readme its firmware; signals.json never counts", () => {
  const last = new Map([
    ["data/boards/espressif/devkit/board.md", "2026-10-01T00:00:00Z"],
    ["data/socs/esp32/chip.md", "2026-09-01T00:00:00Z"],
    ["data/firmware/wled/firmware.md", "2026-10-05T00:00:00Z"],
    ["data/firmware/wled/signals.json", "2026-11-28T00:00:00Z"],
    ["data/firmware/wled/readme.en.md", "2026-11-12T00:00:00Z"],
    ["data/recipes/devkit__wled/recipe.md", "2026-11-10T00:00:00Z"],
  ]);
  const records = [
    { path: "data/boards/espressif/devkit/board.md", fields: { id: "devkit" } },
    { path: "data/socs/esp32/chip.md", fields: { id: "esp32" } },
    { path: "data/firmware/wled/firmware.md", fields: { id: "wled" } },
    { path: "data/firmware/wled/signals.json", fields: { id: "wled" } },
    { path: "data/firmware/wled/readme.en.md", fields: {} },
    { path: "data/recipes/devkit__wled/recipe.md", fields: { id: "devkit__wled", board: "devkit", firmware: "wled" } },
  ];
  assert.deepEqual(entityDates(records, last), {
    parts: { devkit: "2026-11-10T00:00:00Z", esp32: "2026-09-01T00:00:00Z" },
    firmware: { wled: "2026-11-12T00:00:00Z" },
  });
});

const GIT = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"];
function commitAt(repo: string, date: string, files: Record<string, string>) {
  for (const [path, body] of Object.entries(files)) {
    mkdirSync(dirname(join(repo, path)), { recursive: true });
    writeFileSync(join(repo, path), body);
  }
  execFileSync("git", ["-C", repo, "add", "-A"]);
  execFileSync("git", ["-C", repo, ...GIT, "commit", "-q", "-m", date], { env: { ...process.env, GIT_AUTHOR_DATE: date, GIT_COMMITTER_DATE: date } });
}

test("generate dates every record from real commits, end to end, and twice identically", () => {
  const repo = mkdtempSync(join(tmpdir(), "lastmod-repo-"));
  try {
    execFileSync("git", ["-C", repo, "init", "-q"]);
    commitAt(repo, "2026-09-01T12:00:00+00:00", {
      "data/boards/espressif/devkit/board.md": "---\nid: devkit\n---\n",
      "data/modules/wroom/module.md": "---\nid: wroom\n---\n",
      "data/firmware/wled/firmware.md": "---\nid: wled\n---\n",
    });
    commitAt(repo, "2026-10-15T09:30:00-03:00", { "data/recipes/devkit__wled/recipe.md": "---\nid: devkit__wled\nboard: devkit\nfirmware: wled\n---\n" });
    commitAt(repo, "2026-11-20T00:00:00+00:00", { "data/firmware/wled/signals.json": "{}\n", "apps/web/x.txt": "not data\n" });
    const out = join(repo, "out.json");
    const result = generate({ cwd: repo, env: {}, output: out });
    assert.equal(result.written, true);
    const first = readFileSync(out, "utf8");
    const data = JSON.parse(first);
    assert.deepEqual(data.parts, { devkit: "2026-10-15T09:30:00-03:00", wroom: "2026-09-01T12:00:00Z" });
    assert.deepEqual(data.firmware, { wled: "2026-10-15T09:30:00-03:00" });
    assert.equal(data.head, execFileSync("git", ["-C", repo, "rev-parse", "HEAD"], { encoding: "utf8" }).trim());
    generate({ cwd: repo, env: {}, output: out });
    assert.equal(readFileSync(out, "utf8"), first);
    assert.deepEqual(parseDataLastmod(data), { parts: data.parts, firmware: data.firmware });
  } finally {
    rmSync(repo, { recursive: true, force: true });
  }
});

test("a shallow clone it cannot deepen writes no file and removes a stale one (fail closed)", () => {
  const repo = mkdtempSync(join(tmpdir(), "lastmod-src-"));
  const clone = mkdtempSync(join(tmpdir(), "lastmod-shallow-"));
  try {
    execFileSync("git", ["-C", repo, "init", "-q"]);
    commitAt(repo, "2026-09-01T12:00:00+00:00", { "data/boards/a/b/board.md": "---\nid: b\n---\n" });
    commitAt(repo, "2026-10-01T12:00:00+00:00", { "data/firmware/f/firmware.md": "---\nid: f\n---\n" });
    execFileSync("git", ["clone", "-q", "--depth", "1", `file://${repo}`, join(clone, "c")]);
    const out = join(clone, "out.json");
    writeFileSync(out, '{"parts":{"b":"2020-01-01T00:00:00Z"},"firmware":{}}');
    const result = generate({ cwd: join(clone, "c"), env: {}, output: out });
    assert.equal(result.written, false);
    assert.match(result.reason, /shallow/);
    assert.equal(existsSync(out), false);
  } finally {
    rmSync(repo, { recursive: true, force: true });
    rmSync(clone, { recursive: true, force: true });
  }
});

test("the shallow clone is deepened only from Vercel's own GitHub repository variables", () => {
  assert.equal(publicCloneUrl({ VERCEL_GIT_PROVIDER: "github", VERCEL_GIT_REPO_OWNER: "fcavalcantirj", VERCEL_GIT_REPO_SLUG: "esp-atlas" }),
    "https://github.com/fcavalcantirj/esp-atlas.git");
  assert.equal(publicCloneUrl({}), null);
  assert.equal(publicCloneUrl({ VERCEL_GIT_PROVIDER: "gitlab", VERCEL_GIT_REPO_OWNER: "o", VERCEL_GIT_REPO_SLUG: "s" }), null);
  assert.equal(publicCloneUrl({ VERCEL_GIT_PROVIDER: "github", VERCEL_GIT_REPO_OWNER: "o/../x", VERCEL_GIT_REPO_SLUG: "s" }), null);
});

test("the runtime reader accepts only well-formed date maps", () => {
  const good = { head: "abc", parts: { a: "2026-11-01T00:00:00Z" }, firmware: { f: "2026-11-01T00:00:00-03:00" } };
  assert.deepEqual(parseDataLastmod(good), { parts: good.parts, firmware: good.firmware });
  for (const bad of [null, {}, { parts: {}, firmware: [] }, { parts: { a: "2026-11-01" }, firmware: {} }, { parts: { a: 1 }, firmware: {} }]) {
    assert.equal(parseDataLastmod(bad), null);
  }
  assert.equal(readDataLastmod(join(tmpdir(), "no-such-lastmod-file.json")), null);
  assert.equal(latestDate([undefined, "2026-11-01T00:00:00Z", "2026-10-31T23:00:00-03:00"]), "2026-10-31T23:00:00-03:00");
  assert.deepEqual(lastModifiedEntry(undefined), {});
});

test("catalogRoutes puts each record's own date on its URL, a brand hub its parts' latest, and no date where none is known", () => {
  const parts = [
    { id: "devkit", type: "board", vendor_or_brand: "espressif" },
    { id: "wroom", type: "module", vendor_or_brand: "espressif" },
    { id: "feather", type: "board", vendor_or_brand: "adafruit" },
  ];
  const lastmod = { parts: { devkit: "2026-10-15T09:30:00-03:00", wroom: "2026-11-01T00:00:00Z" }, firmware: { wled: "2026-09-01T00:00:00Z" } };
  const { partRoutes, brandRoutes, firmwareRoutes } = catalogRoutes("https://x.test", parts, [{ id: "wled" }, { id: "tasmota" }], lastmod);
  assert.deepEqual(partRoutes.map((r) => [r.url, r.lastModified]), [
    ["https://x.test/parts/devkit", "2026-10-15T09:30:00-03:00"],
    ["https://x.test/parts/wroom", "2026-11-01T00:00:00Z"],
    ["https://x.test/parts/feather", undefined],
  ]);
  assert.deepEqual(brandRoutes.map((r) => [r.url, r.lastModified]), [
    ["https://x.test/brands/adafruit", undefined],
    ["https://x.test/brands/espressif", "2026-11-01T00:00:00Z"],
  ]);
  assert.deepEqual(firmwareRoutes.map((r) => [r.url, r.lastModified]), [
    ["https://x.test/firmware/wled", "2026-09-01T00:00:00Z"],
    ["https://x.test/firmware/tasmota", undefined],
  ]);
  assert.ok([...partRoutes, ...brandRoutes, ...firmwareRoutes].every((r) => !("lastModified" in r) || r.lastModified !== undefined));
  const none = catalogRoutes("https://x.test", parts, [{ id: "wled" }], null);
  assert.ok([...none.partRoutes, ...none.brandRoutes, ...none.firmwareRoutes].every((r) => !("lastModified" in r)));
});

const source = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");

test("no clock anywhere on the lastmod path", () => {
  for (const path of ["app/sitemap.ts", "lib/sitemap-routes.ts", "lib/sitemap-lastmod.ts", "scripts/data-lastmod.mjs"]) {
    assert.doesNotMatch(source(path), /new Date\(|Date\.now\(/, path);
  }
});

test("the sitemap reads the build's lastmod file, the build writes it first, and the function ships it", () => {
  assert.match(source("app/sitemap.ts"), /catalogRoutes\(SITE_URL, parts, firmware, readDataLastmod\(\)\)/);
  const { scripts } = JSON.parse(source("package.json")) as { scripts: Record<string, string> };
  assert.match(scripts["vercel-build"], /^node scripts\/data-lastmod\.mjs && .*next build/);
  assert.match(source("next.config.ts"), /"\/sitemap\.xml": \["\.\/lib\/generated\/data-lastmod\.json"\]/);
});

test("every committed part, firmware and recipe record in this repository is one the build dates", () => {
  const root = execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim();
  const files = execFileSync("git", ["-C", root, "ls-files", "--", "data/boards", "data/modules", "data/socs", "data/firmware", "data/recipes"], { encoding: "utf8" })
    .split("\n").filter((path) => path.endsWith(".md"));
  assert.ok(files.length > 0);
  assert.deepEqual(files.filter((path) => !isRecordPath(path)), []);
});

function gitAt(repo: string, date: string, args: string[]) {
  execFileSync("git", ["-C", repo, ...GIT, ...args], { env: { ...process.env, GIT_AUTHOR_DATE: date, GIT_COMMITTER_DATE: date } });
}

// Review BLOCK on #2200 (2026-11-28): one whole-tree `git log -- data` listed files a branch edited and then
// reverted before merging, so 13 boards got the date of the revert although main's file never changed. Dates are
// read along main's own first-parent line, each merge counted by what it changed on main.
test("a branch that edits a record and reverts it before merging does not move the record's date", () => {
  const repo = mkdtempSync(join(tmpdir(), "lastmod-revert-"));
  try {
    execFileSync("git", ["-C", repo, "init", "-q", "-b", "main"]);
    commitAt(repo, "2026-09-30T14:22:46-03:00", {
      "data/boards/um/tinys3/board.md": "---\nid: tinys3\n---\n",
      "data/boards/um/pros3/board.md": "---\nid: pros3\n---\n",
    });
    gitAt(repo, "2026-11-20T00:00:00Z", ["checkout", "-q", "-b", "jr/tick"]);
    commitAt(repo, "2026-11-21T00:00:00Z", { "data/boards/um/tinys3/board.md": "---\nid: tinys3\nplatformio: x\n---\n" });
    commitAt(repo, "2026-11-22T08:28:01-03:00", { "data/boards/um/tinys3/board.md": "---\nid: tinys3\n---\n" });
    commitAt(repo, "2026-11-22T09:00:00Z", { "data/boards/um/pros3/board.md": "---\nid: pros3\nusb: kept\n---\n" });
    gitAt(repo, "2026-11-23T10:00:00Z", ["checkout", "-q", "main"]);
    gitAt(repo, "2026-11-23T10:00:00Z", ["merge", "-q", "--no-ff", "-m", "Merge jr/tick", "jr/tick"]);
    const out = join(repo, "out.json");
    assert.equal(generate({ cwd: repo, env: {}, output: out }).written, true);
    assert.deepEqual(JSON.parse(readFileSync(out, "utf8")).parts, {
      tinys3: "2026-09-30T14:22:46-03:00",   // net unchanged on main: keeps its own date
      pros3: "2026-11-23T10:00:00Z",          // changed on main by the merge: the date it reached main
    });
  } finally {
    rmSync(repo, { recursive: true, force: true });
  }
});
