import { test, expect, type Page } from "@playwright/test";

// The home, an information-architecture redesign (docs/handovers/2026-12-01-home-revamp/IA-r1.md; the owner chose the
// "Bold" Flash Console on 2026-12-03). Three jobs, one section each, nothing on top: the flash console (run firmware X on
// board Y), the firmware roll (what can I run), by board (start from the board I have). Every graphic carries data from
// the fixture catalog: fixture-00 has a known-good, in-browser (release-bin) recipe on fixture-board.
const SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="#c33"/></svg>';
const errors: string[] = [];
const seen: string[] = [];

test.beforeEach(async ({ page }) => {
  errors.length = 0;
  seen.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (msg) => { if (msg.text().startsWith("[analytics] ")) seen.push(msg.text().replace(/\s+/g, " ")); });
  await page.route(/google-analytics|googletagmanager/, (route) => route.abort());
  await page.route(/raw\.githubusercontent\.com/, (route) => route.fulfill({ contentType: "image/svg+xml", body: SVG }));
});
test.afterEach(() => { expect(errors).toEqual([]); });

async function open(page: Page) {
  await page.goto("/");
  await expect(page.locator(".flash-console")).toBeVisible();
}

/** Hydrated once the theme toggle knows the resolved theme (it renders "Toggle theme" until mounted). */
async function hydrated(page: Page) {
  await expect(page.locator(".icon-btn[aria-pressed]").first()).not.toHaveAttribute("aria-label", "Toggle theme");
}

test("nothing sits on top: the flash console is the first thing in main, and it carries the page's h1", async ({ page }) => {
  await open(page);
  const first = await page.locator("main").evaluate((main) =>
    Array.from(main.children).find((el) => el.checkVisibility() && el.tagName !== "SCRIPT")?.className ?? "");
  expect(first).toContain("flash-console");
  await expect(page.locator(".home-intro, .home-standfirst")).toHaveCount(0);
  await expect(page.locator(".flash-console h1")).toHaveCount(1);
});

test("the console is pre-filled from data: the first firmware with a known-good recipe, on that board", async ({ page }) => {
  await open(page);
  const console_ = page.locator(".flash-console");
  await expect(console_.getByLabel("Firmware", { exact: true })).toHaveValue("fixture-00");
  await expect(console_.getByLabel("Board", { exact: true })).toHaveValue("fixture-board");
  await expect(console_.locator(".console-col--recipe")).toContainText("known-good");
  await expect(console_.locator(".console-col--board")).toContainText("Fixture board");
  await expect(console_.locator("summary.flash-action-summary")).toContainText("Flash");   // FlashAction, as on firmware pages
});

test("the board picker offers only boards that have a recipe for the chosen firmware", async ({ page }) => {
  await open(page);
  const options = await page.locator(".flash-console").getByLabel("Board", { exact: true }).locator("option").evaluateAll(
    (els) => els.map((el) => (el as HTMLOptionElement).value));
  expect(options).toEqual(["fixture-board"]);
});

test("the firmware roll shows the 12 in API order, the in-browser mark only where a rail exists, and all firmware", async ({ page }) => {
  await open(page);
  const roll = page.locator("section.firmware-roll");
  const tiles = roll.locator(".home-card");
  await expect(tiles).toHaveCount(12);
  const api = await (await page.request.get("http://127.0.0.1:8766/examples")).json();
  const expected = api.results.slice(0, 12).map((e: { firmware: string }) => `/firmware/${e.firmware}`);
  expect(await tiles.evaluateAll((els) => els.map((a) => a.getAttribute("href")))).toEqual(expected);
  await expect(roll.locator('.home-card[href="/firmware/fixture-00"] .rail-mark')).toHaveCount(1);
  await expect(roll.locator(".rail-mark")).toHaveCount(1);
  await expect(roll.locator('a[href="/firmware"]')).toBeVisible();
});

test("by board lists the boards with recipes, with their firmware count, and no picture unless one is cited", async ({ page }) => {
  await open(page);
  const tile = page.locator('section.board-row a.board-tile[href="/parts/fixture-board"]');
  await expect(tile).toContainText("Fixture board");
  await expect(tile).toContainText("1 firmware");
  await expect(tile.locator("img")).toHaveCount(0);
  await expect(page.locator('section.board-row a[href="/boards"]')).toBeVisible();
});

test("what left the home is one link away in the site footer, with no second link strip above it", async ({ page }) => {
  await open(page);
  await expect(page.locator(".example-group, details.spec-wizard, #browse-firmware, #browse-chip, #browse-brand")).toHaveCount(0);
  await expect(page.locator("main nav")).toHaveCount(0);
  for (const href of ["/compare", "/atlas", "/brands", "/boards", "/firmware", "/how-we-work"]) {
    await expect(page.locator(`footer a[href="${href}"]`).first()).toBeVisible();
  }
});

test("the live line reports the catalog's own counts", async ({ page }) => {
  await open(page);
  const live = page.locator(".console-live");
  await expect(live).toContainText("49 FIRMWARE");
  await expect(live).toContainText("1 RECIPE");
});

test("a phone shows the console with its action in the first screen, and the roll in three columns (the Bold comp)", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "phone layout");
  await open(page);
  const action = await page.locator(".flash-console summary.flash-action-summary").boundingBox();
  expect(action!.y + action!.height).toBeLessThanOrEqual(page.viewportSize()!.height);
  const lefts = await page.locator("section.firmware-roll .home-card").evaluateAll((els) =>
    els.slice(0, 6).map((el) => Math.round(el.getBoundingClientRect().left)));
  expect(new Set(lefts).size).toBe(3);
});

test("a desktop reads the console left to right, firmware → recipe → board, and the roll in six columns", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "desktop layout");
  await open(page);
  const panes = await page.locator(".console-fw, .console-recipe, .console-board").evaluateAll((els) => els.map((el) => {
    const r = el.getBoundingClientRect(); return { top: Math.round(r.top), left: Math.round(r.left) };
  }));
  expect(panes).toHaveLength(3);
  expect(panes[0].left).toBeLessThan(panes[1].left);
  expect(panes[1].left).toBeLessThan(panes[2].left);
  expect(Math.abs(panes[0].top - panes[2].top)).toBeLessThanOrEqual(4);
  const lefts = await page.locator("section.firmware-roll .home-card").evaluateAll((els) =>
    els.map((el) => Math.round(el.getBoundingClientRect().left)));
  expect(new Set(lefts).size).toBe(6);
});

test("motion reports real state, and stops for prefers-reduced-motion", async ({ page }) => {
  await open(page);
  await hydrated(page);
  const running = () => page.locator(".flash-console").evaluate((el) =>
    el.getAnimations({ subtree: true }).filter((a) => a.playState === "running").length);
  expect(await running()).toBeGreaterThan(0);                 // the dots travel: the chosen pair has a recipe
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  await expect(page.locator(".flash-console")).toBeVisible();
  expect(await running()).toBe(0);
});

test("typing a question still answers on the home (the ask frame under the comp's sections)", async ({ page }) => {
  await open(page);
  await hydrated(page);
  const box = page.locator(".home-ask").getByLabel("Tell me what you want to build or run…");
  await box.fill("satellite tracker");
  await box.press("Enter");
  await expect.poll(() => seen.some((e) => e.startsWith("[analytics] intent_submit"))).toBe(true);
  await expect(page.getByRole("region", { name: "Your atlas answer" })).toBeVisible();
});

test("a roll tile fires example_click as before", async ({ page }) => {
  await open(page);
  await hydrated(page);
  await page.locator("section.firmware-roll .home-card").first().click();
  await expect.poll(() => seen).toContain("[analytics] example_click {example: fixture-00, kind: firmware}");
});

test("a 360 px phone has no sideways scroll and every control in the first two screens is at least 44 px", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "phone layout");
  await page.setViewportSize({ width: 360, height: 780 });
  await open(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  const small = await page.locator("main").evaluate((main, limit) => Array.from(main.querySelectorAll("a, button, summary, select, input"))
    .filter((el) => {
      const r = el.getBoundingClientRect();
      if (!el.checkVisibility() || r.top + scrollY >= limit) return false;
      const parent = el.parentElement!;
      const inSentence = parent.tagName === "P" && Array.from(parent.childNodes).some((n) => n.nodeType === Node.TEXT_NODE && n.textContent!.trim());
      return !inSentence && r.height < 44;
    })
    .map((el) => `${(el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 30)} (${Math.round(el.getBoundingClientRect().height)} px)`), 2 * 780);
  expect(small).toEqual([]);
});
