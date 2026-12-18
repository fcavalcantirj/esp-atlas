import { test, expect, type Page } from "@playwright/test";

// The home's shared header and roll checks (from the first revamp, PR #2403; the IA redesign of 2026-12-03 moved the
// rest to home-console.spec.ts). The home page revamp, mobile first (docs/handovers/2026-12-01-home-revamp, PLAN-r1 approved 2026-12-03). The owner's
// phone is about 360 px wide; these pin the measured problems of the old first screen: names cut by a two-line clamp,
// the same firmware listed two and three times, a header control clipped at 360 px, small tap targets, a two-line
// provenance footer on every shelf card. Order, data and analytics events stay exactly as before.
const SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="#c33"/></svg>';
const errors: string[] = [];
const seen: string[] = [];

test.beforeEach(async ({ page }) => {
  errors.length = 0;
  seen.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  // track()'s dev console line ("[analytics]", name, params), as flash-outcome.spec.ts reads it
  page.on("console", (msg) => { if (msg.text().startsWith("[analytics] ")) seen.push(msg.text().replace(/\s+/g, " ")); });
  await page.route(/google-analytics|googletagmanager/, (route) => route.abort());
  await page.route(/raw\.githubusercontent\.com/, (route) => route.fulfill({ contentType: "image/svg+xml", body: SVG }));
});
test.afterEach(() => { expect(errors).toEqual([]); });

async function open(page: Page) {
  await page.goto("/");
  await expect(page.locator(".home-card").first()).toBeVisible();
}

/** The page has hydrated once the theme toggle knows the resolved theme (it renders "Toggle theme" until mounted). */
async function hydrated(page: Page) {
  await expect(page.locator(".icon-btn[aria-pressed]").first()).not.toHaveAttribute("aria-label", "Toggle theme");
}

test("a 360 px phone: no sideways scroll, a header of logo and Menu, the display settings inside the menu", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "phone header");
  await page.setViewportSize({ width: 360, height: 780 });
  await open(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  const row = await page.locator(".site-header-inner > *").evaluateAll((els) => els
    .filter((el) => el.checkVisibility())
    .map((el) => ({ cls: el.className, right: el.getBoundingClientRect().right })));
  expect(row.map((el) => el.cls)).toEqual(["site-logo", "site-menu"]);
  const controls = await page.locator(".site-header a, .site-header button, .site-header summary").evaluateAll((els) => els
    .filter((el) => el.checkVisibility())
    .map((el) => el.getBoundingClientRect().right));
  for (const right of controls) expect(right).toBeLessThanOrEqual(360);

  await hydrated(page);
  await page.locator(".site-menu-button").focus();
  await page.keyboard.press("Enter");
  const menu = page.locator(".site-menu");
  await expect(menu.getByRole("group", { name: "Text size" })).toBeVisible();
  await expect(menu.getByRole("button", { name: "Switch to dark theme" })).toBeVisible();
  let reached = "";
  for (let i = 0; i < 16 && reached !== "Switch to dark theme"; i++) {
    await page.keyboard.press("Tab");
    reached = await page.evaluate(() => document.activeElement?.closest(".site-menu") ? document.activeElement.getAttribute("aria-label") ?? "" : "");
  }
  expect(reached).toBe("Switch to dark theme");
  const opened = await page.locator(".site-menu a, .site-menu button").evaluateAll((els) => els
    .filter((el) => el.checkVisibility())
    .map((el) => ({ right: el.getBoundingClientRect().right, height: el.getBoundingClientRect().height })));
  for (const el of opened) {
    expect(el.right).toBeLessThanOrEqual(360);
    expect(el.height).toBeGreaterThanOrEqual(44);
  }
});

test("a desktop header is unchanged: the display settings stay in the header row and there is no menu", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "desktop header");
  await open(page);
  await expect(page.locator(".site-header-inner > .header-controls")).toBeVisible();
  await expect(page.locator(".site-menu")).toBeHidden();
  await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
});

test("the phone menu's display settings fire font_size_change and theme_change", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "phone menu");
  await page.emulateMedia({ colorScheme: "light" });
  await open(page);
  await hydrated(page);
  await page.locator(".site-menu-button").click();
  const menu = page.locator(".site-menu");
  await menu.getByRole("button", { name: "A+ larger text" }).click();
  await expect.poll(() => seen).toContain("[analytics] font_size_change {scale: 1.125, direction: up}");
  await menu.getByRole("button", { name: "Switch to dark theme" }).click();
  await expect.poll(() => seen).toContain("[analytics] theme_change {theme: dark}");
});

// Long names in the three-column phone roll must fit at the readable text size.
const LIVE_NAMES = ["Flipper Zero Meets Cardputers", "Area512 for Cardputer ADV", "Evil Portal for Cardputer", "ESP32 Marauder"];

test("a phone wraps full firmware names at a readable size in the Bold comp's three columns", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "phone layout");
  await page.goto("/");
  await expect(page.locator(".home-card").first()).toBeVisible();
  const names = await page.locator(".home-card-name").evaluateAll((els, live) => els.map((el, i) => {
    el.textContent = live[i % live.length];
    const style = getComputedStyle(el);
    const fontSize = parseFloat(style.fontSize);
    const lines = Math.round(el.getBoundingClientRect().height / parseFloat(style.lineHeight));
    return { name: el.textContent, clipped: el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1,
      fontSize, lines };
  }), LIVE_NAMES);
  expect(names).toHaveLength(12);
  for (const n of names) {
    expect(n.clipped, n.name!).toBe(false);
    expect(n.fontSize, n.name!).toBeGreaterThanOrEqual(13.99);
    expect(n.lines, n.name!).toBeLessThanOrEqual(3);
  }
});

test("neither list repeats a firmware or a board", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".home-card").first()).toBeVisible();
  for (const selector of ["section.firmware-roll a.home-card", "section.board-row a.board-tile"]) {
    const hrefs = await page.locator(selector).evaluateAll((els) => els.map((a) => a.getAttribute("href")));
    expect(hrefs.filter((h, i) => hrefs.indexOf(h) !== i), selector).toEqual([]);
  }
});
