import { test, expect, type Page } from "@playwright/test";

// site-360 leftovers S2b (owner 2026-11-29/30): the first screen is a grid of the most-wanted firmware with their
// own marks. A phone shows one header row, a one-line headline and at least 6 whole cards above the fold at 390x844
// (one column since the home revamp, 2026-12-03); a desktop shows 12 cards in 4-6 columns. A mark is drawn only from the cited `logo` the API sends; everything
// else is a monogram. The fixture API sends a pinned SVG for fixture-00 and an emoji for fixture-02.
const SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="#c33"/></svg>';
const errors: string[] = [];

test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route(/google-analytics|googletagmanager/, (route) => route.abort());
  await page.route(/raw\.githubusercontent\.com/, (route) => route.fulfill({ contentType: "image/svg+xml", body: SVG }));
});
test.afterEach(() => { expect(errors).toEqual([]); });

async function cards(page: Page) {
  await page.goto("/");
  await expect(page.locator(".home-card").first()).toBeVisible();
  return page.evaluate(() => Array.from(document.querySelectorAll(".home-card")).map((a) => {
    const r = a.getBoundingClientRect();
    return { top: r.top + scrollY, bottom: r.bottom + scrollY, left: Math.round(r.left), href: a.getAttribute("href"),
      img: a.querySelector("img")?.getAttribute("alt") ?? null, emoji: a.querySelector("[role=img]")?.textContent ?? null,
      monogram: a.querySelector(".home-card-mark--monogram")?.textContent ?? null };
  }));
}

// The home IA redesign (2026-12-03): the flash console comes first; the roll is two columns on a phone.
for (const colorScheme of ["light", "dark"] as const) {
  test(`a phone shows at least six whole cards above the fold (${colorScheme})`, async ({ page }, info) => {
    test.skip(info.project.name !== "mobile", "phone layout");
    await page.emulateMedia({ colorScheme });
    const list = await cards(page);
    const fold = page.viewportSize()!.height;
    expect(list.length).toBe(12);                                                      // the roll follows the console (IA-r1)
    expect(fold).toBeGreaterThan(0);
    expect(new Set(list.slice(0, 6).map((c) => c.left)).size).toBe(3);              // three columns (the owner's Bold comp, 2026-12-03)
    const header = await page.locator(".site-header").boundingBox();
    expect(header!.height).toBeLessThanOrEqual(64);                                   // one header row
  });
}

test("a desktop shows twelve cards in four to six columns", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "desktop layout");
  const list = await cards(page);
  expect(list).toHaveLength(12);
  const firstRow = list.filter((c) => c.top === list[0].top).length;
  expect(firstRow).toBeGreaterThanOrEqual(4);
  expect(firstRow).toBeLessThanOrEqual(6);
});

test("a cited logo is an image, an emoji is text, every other card is a monogram", async ({ page }) => {
  const list = await cards(page);
  const byId = Object.fromEntries(list.map((c) => [c.href, c]));
  expect(byId["/firmware/fixture-00"].img).toBe("Equal name logo");
  expect(byId["/firmware/fixture-02"].emoji).toBe("\u{1F988}");
  const plain = list.filter((c) => c.href !== "/firmware/fixture-00" && c.href !== "/firmware/fixture-02");
  expect(plain.length).toBeGreaterThan(0);
  for (const c of plain) {                                                             // no logo field: never an image
    expect(c.img).toBeNull();
    expect(c.monogram).toMatch(/^[A-Z0-9]{1,2}$/);
  }
});

test("cards follow the API order when no order file exists, and lead to firmware pages", async ({ page }) => {
  const list = await cards(page);
  const api = await (await page.request.get("http://127.0.0.1:8766/examples")).json();
  const expected = api.results.filter((e: { kind: string }) => e.kind === "firmware").slice(0, list.length)
    .map((e: { firmware: string }) => `/firmware/${e.firmware}`);
  expect(list.map((c) => c.href)).toEqual(expected);
});

test("the phone menu opens from the keyboard and holds the site's links", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "phone menu");
  await page.goto("/");
  await expect(page.getByRole("navigation", { name: "Primary" })).toBeHidden();
  const button = page.locator(".site-menu-button");
  await button.focus();
  await page.keyboard.press("Enter");
  const menu = page.getByRole("navigation", { name: "Menu" });
  await expect(menu.getByRole("link", { name: "Boards" })).toBeVisible();
  await expect(menu.getByRole("link", { name: "Firmware" })).toBeVisible();
});

// The owner's Bold comp: console, firmware, by board, nothing else between them; the ask box (IA-r1's typing mode) is its
// own frame under the board row; the atlas is linked from the footer.
test("the ask frame sits under the comp's sections, and the atlas is linked in the footer", async ({ page }) => {
  await page.goto("/");
  const boards = (await page.locator("section.board-row").boundingBox())!;
  const prompt = (await page.locator(".home-ask .intent-prompt").boundingBox())!;
  expect(prompt.y).toBeGreaterThanOrEqual(boards.y + boards.height);
  await expect(page.getByLabel("Tell me what you want to build or run…")).toBeVisible();
  await expect(page.locator("main a[href='/atlas']")).toHaveCount(0);
  await expect(page.locator("footer a[href='/atlas']")).toBeVisible();
});

// The shelf's design language on the first screen (owner, 2026-11-30: "missing orange details, look below, then
// cards up"): the shelf's one-line description under the name, and the "GitHub repo · as of …" provenance kept in the
// glance's title and aria-label instead of its own line (the shelf below too since 2026-12-03; the record page draws it).
// IA-r1 (Bold tiles): name, boards and the glance; the description lives on the firmware page.
test("a roll tile keeps its provenance in the glance's title", async ({ page }) => {
  await page.goto("/");
  const first = page.locator(".home-card").first();
  await expect(first.locator(".home-card-desc")).toHaveCount(0);
  await expect(page.locator(".home-card .popularity-glance-scope")).toHaveCount(0);
  await expect(first.locator(".popularity-glance")).toHaveAttribute("title", /GitHub repo · /);
  await expect(first.locator(".popularity-glance")).toHaveAttribute("aria-label", /GitHub repo · /);
  await expect(page.locator(".example-card .popularity-glance-scope")).toHaveCount(0);          // the shelf too (2026-12-03)
  const noDesc = page.locator('.home-card[href="/firmware/fixture-02"]');
  await expect(noDesc.locator(".home-card-desc")).toHaveCount(0);                                // none, no blank line
});

// The cards' accent (owner, 2026-11-30: "where's the orange details?"): screenshots for the PR when HOME_SHOTS is set.
for (const [w, h] of [[390, 844], [1440, 900]] as const) {
  for (const scheme of ["light", "dark"] as const) {
    test(`home cards with the accent ${w}x${h} ${scheme}`, async ({ page }) => {
      test.skip(!process.env.HOME_SHOTS, "HOME_SHOTS not set");
      await page.setViewportSize({ width: w, height: h });
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto("/");
      const line = page.locator(".home-card-line").first();
      await expect(line).toBeVisible();
      const color = await line.evaluate((el) => getComputedStyle(el).color);
      expect(color).not.toBe(await page.locator(".home-card-name").first().evaluate((el) => getComputedStyle(el).color));
      await page.screenshot({ path: `${process.env.HOME_SHOTS}/home-accent-${w}x${h}-${scheme}.png` });
    });
  }
}
