import { test, expect, type Page } from "@playwright/test";

// The home page revamp, mobile first (docs/handovers/2026-12-01-home-revamp, PLAN-r1 approved 2026-12-03). The owner's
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

for (const colorScheme of ["light", "dark"] as const) {
  test(`a phone at 390x844 shows at least eight whole grid entries above the fold (${colorScheme})`, async ({ page }, info) => {
    test.skip(info.project.name !== "mobile", "phone layout");
    await page.emulateMedia({ colorScheme });
    await open(page);
    const bottoms = await page.locator(".home-card").evaluateAll((els) => els.map((el) => el.getBoundingClientRect().bottom));
    expect(bottoms.filter((bottom) => bottom <= 844).length).toBeGreaterThanOrEqual(8);
  });
}

// Live names the old two-line clamp cut at 360-390 px (spike, 2026-12-03); each is 28 characters or fewer.
const LIVE_NAMES = ["Flipper Zero Meets Cardputer", "Area512 for Cardputer ADV", "Evil Portal for Cardputer", "ESP32 Marauder"];

test("a phone never cuts a firmware name of 28 characters or fewer", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "phone layout");
  await open(page);
  const names = await page.locator(".home-card-name").evaluateAll((els, live) => els.map((el, i) => {
    el.textContent = live[i % live.length];
    const lineHeight = parseFloat(getComputedStyle(el).lineHeight);
    return {
      name: el.textContent,
      clipped: el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1,
      lines: Math.round(el.getBoundingClientRect().height / lineHeight),
    };
  }), LIVE_NAMES);
  expect(names).toHaveLength(12);
  for (const n of names) {
    expect(n.name!.length).toBeLessThanOrEqual(28);
    expect(n, n.name!).toMatchObject({ clipped: false, lines: 1 });
  }
});

// The "Popular firmware" list stays (owner via the validator, 2026-12-03) and may repeat the shelf below two screens.
// This fixture has neither the "Build a project" nor the "Just show me" shelf, so on a 1440x1000 desktop that list
// starts inside two screens here; on the real page those shelves sit above it. The two-screen rule with the popular
// list included is measured on the real page (spike/spike.cjs, PR body); here it covers the grid and the shelf.
test("no firmware shows twice in the first two screens, and the grid's twelve never repeat below", async ({ page }) => {
  await open(page);
  const vh = page.viewportSize()!.height;
  const links = await page.locator("main a[href^='/firmware/']").evaluateAll((els) => els.map((a) => ({
    href: a.getAttribute("href")!,
    top: a.getBoundingClientRect().top + scrollY,
    grid: a.closest(".home-grid") !== null,
    popular: a.closest(".browse-section--firmware") !== null,
  })));
  const early = links.filter((l) => l.top < 2 * vh && !l.popular).map((l) => l.href);
  expect(early.filter((href, i) => early.indexOf(href) !== i)).toEqual([]);
  const grid = new Set(links.filter((l) => l.grid).map((l) => l.href));
  expect(grid.size).toBe(12);
  expect(links.filter((l) => !l.grid && grid.has(l.href)).map((l) => l.href)).toEqual([]);
  expect(links.filter((l) => l.popular)).toHaveLength(8);                    // the popular list is kept, grid excluded
});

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

// WCAG 2.5.8's inline exception: a link inside a sentence (its parent paragraph has text of its own) is exempt.
test("every link, button and summary in the first two screens is at least 44 px tall", async ({ page }) => {
  await open(page);
  const vh = page.viewportSize()!.height;
  const small = await page.locator("main").evaluate((main, limit) => Array.from(main.querySelectorAll("a, button, summary"))
    .filter((el) => {
      // checkVisibility(): a closed <details> keeps its content laid out (content-visibility: hidden) in Chrome
      const r = el.getBoundingClientRect();
      if (!el.checkVisibility() || r.top + scrollY >= limit) return false;
      const parent = el.parentElement!;
      const inSentence = parent.tagName === "P" && Array.from(parent.childNodes).some((n) => n.nodeType === Node.TEXT_NODE && n.textContent!.trim());
      return !inSentence && r.height < 44;
    })
    .map((el) => `${(el.textContent ?? "").trim().slice(0, 30)} (${Math.round(el.getBoundingClientRect().height)} px)`), 2 * vh);
  expect(small).toEqual([]);
});

test("a desktop shows twelve cards in four columns, each meta row on one line, no text overlapping", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "desktop layout");
  await open(page);
  const list = await page.locator(".home-card").evaluateAll((els) => els.map((card) => {
    const box = (selector: string) => {
      const el = card.querySelector(selector);
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return { l: r.left, t: r.top, r: r.right, b: r.bottom, font: parseFloat(getComputedStyle(el).fontSize) };
    };
    return {
      left: Math.round(card.getBoundingClientRect().left),
      meta: box(".home-card-meta"),
      line: box(".home-card-line"),
      glance: box(".popularity-glance"),
      text: [".home-card-mark", ".home-card-name", ".home-card-desc", ".home-card-line", ".popularity-glance"].map(box),
    };
  }));
  expect(list).toHaveLength(12);
  expect(new Set(list.map((c) => c.left)).size).toBe(4);
  for (const [i, card] of list.entries()) {
    expect(card.meta, `card ${i} meta row`).not.toBeNull();
    expect(card.line!.b - card.line!.t, `card ${i} line on one line`).toBeLessThan(2 * card.line!.font);
    expect(Math.abs(card.glance!.t - card.line!.t), `card ${i} glance beside the line`).toBeLessThanOrEqual(4);
    const boxes = card.text.filter((b) => b !== null);
    for (let a = 0; a < boxes.length; a++) {
      for (let b = a + 1; b < boxes.length; b++) {
        const x = Math.min(boxes[a]!.r, boxes[b]!.r) - Math.max(boxes[a]!.l, boxes[b]!.l);
        const y = Math.min(boxes[a]!.b, boxes[b]!.b) - Math.max(boxes[a]!.t, boxes[b]!.t);
        expect(x > 1 && y > 1, `card ${i}: boxes ${a} and ${b} overlap`).toBe(false);
      }
    }
  }
});

test("a shelf card keeps its provenance in the glance's title and aria-label, not as a visible line", async ({ page }) => {
  await open(page);
  const glance = page.locator(".example-card .popularity-glance").first();
  await expect(glance).toHaveAttribute("title", /GitHub repo · /);
  await expect(glance).toHaveAttribute("aria-label", /GitHub repo · /);
  await expect(page.locator(".example-card .popularity-glance-scope")).toHaveCount(0);
});

test("the grid, the shelf and the popular list fire the same events as before", async ({ page }) => {
  await open(page);
  await hydrated(page);
  await page.locator(".home-card").first().click();
  await expect.poll(() => seen).toContain("[analytics] example_click {example: fixture-00, kind: firmware}");

  await open(page);
  await hydrated(page);
  const shelf = page.locator(".example-card").first();
  const shelfId = (await shelf.getAttribute("href"))!.split("/").pop();
  await shelf.click();
  await expect.poll(() => seen).toContain(`[analytics] example_click {example: ${shelfId}, kind: firmware}`);

  await open(page);
  await hydrated(page);
  const popular = page.locator(".browse-section--firmware .browse-link").first();
  const popularId = (await popular.getAttribute("href"))!.split("/").pop();
  await popular.click();
  await expect.poll(() => seen)
    .toContain(`[analytics] result_click {part_id: ${popularId}, part_type: firmware, origin: popular_firmware, position: 1}`);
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
