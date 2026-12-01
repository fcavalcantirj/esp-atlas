import { expect, test, type Page } from "@playwright/test";

// Where to buy (SPEC-monetization.md §2) against the synthetic fixture API: the card is the last aside card, an
// affiliate-tagged link carries its label (AFFILIATE_EXAMPLE_COM is set in playwright.config.ts), a plain link does
// not, a click fires buy_click, and a board with no entries shows no card. SHOTS_DIR=<dir> also saves screenshots.

function analytics(page: Page): string[] {
  const seen: string[] = [];
  page.on("console", (msg) => { if (msg.text().startsWith("[analytics] buy_click")) seen.push(msg.text().replace(/\s+/g, " ")); });
  return seen;
}

const errors: string[] = [];
test.beforeEach(async ({ page, context }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route(/google-analytics|googletagmanager/, (route) => route.abort());
  await context.route(/shop\.example\.com|store\.example\.org/, (route) => route.fulfill({ body: "store", contentType: "text/html" }));
});
test.afterEach(() => { expect(errors).toEqual([]); });

test("the buy card is the last aside card, labels the affiliate link only, and reports the click", async ({ page }, info) => {
  const seen = analytics(page);
  await page.goto("/parts/fixture-board");
  const aside = page.locator("aside.part-aside");
  const card = aside.locator(".where-to-buy");
  await expect(card.getByRole("heading", { name: "Where to buy" })).toBeVisible();
  await expect(aside.locator(".aside-card").last()).toHaveClass(/where-to-buy/);

  const tagged = card.getByRole("link", { name: /Fixture Maker store/ });
  await expect(tagged).toHaveAttribute("href", "https://shop.example.com/products/fixture-board?ref=esp-atlas-test");
  await expect(tagged).toHaveAttribute("rel", "sponsored noopener");
  const plain = card.getByRole("link", { name: /Other Maker store/ });
  await expect(plain).toHaveAttribute("href", "https://store.example.org/p/fixture-board");
  await expect(plain).toHaveAttribute("rel", "noreferrer");
  await expect(card.locator(".buy-affiliate")).toHaveCount(1);
  await expect(tagged.locator("xpath=..").locator(".buy-affiliate")).toHaveText("affiliate link");

  if (process.env.SHOTS_DIR) {
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await card.scrollIntoViewIfNeeded();
      await card.screenshot({ path: `${process.env.SHOTS_DIR}/m1-where-to-buy-${info.project.name}-${scheme}.png` });
    }
  }

  const popup = page.waitForEvent("popup");
  await tagged.click();
  await (await popup).close();
  await expect.poll(() => seen).toEqual([
    "[analytics] buy_click {part_id: fixture-board, host: shop.example.com, vendor: Fixture Maker, kind: maker-store, affiliate: true}",
  ]);
});

test("a board with no buy entries shows no buy card", async ({ page }) => {
  await page.goto("/parts/fixture-board-lonely");
  await expect(page.locator("aside.part-aside .aside-card").first()).toBeVisible();
  await expect(page.locator(".where-to-buy")).toHaveCount(0);
});
