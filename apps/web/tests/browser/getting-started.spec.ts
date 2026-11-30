import { test, expect } from "@playwright/test";

// site-360 leftovers S3 (2026-11-29): the board's cited getting-started guide, in the "Verify my board" area. Only a
// record that cites the field shows it (cite-or-omit); a field without its source row shows nothing.
const LINK = "Official getting-started guide";

test.beforeEach(async ({ page }) => { await page.route(/google-analytics|googletagmanager/, (route) => route.abort()); });

test("a board that cites its getting-started guide links to it from the verify area", async ({ page }) => {
  await page.goto("/parts/fixture-board-guide");
  const link = page.locator("#verify").getByRole("link", { name: LINK });
  await expect(link).toHaveAttribute("href", "https://example.com/fixture-getting-started");
});

for (const board of ["fixture-board-uncited", "fixture-board"]) {
  test(`${board} shows no getting-started link`, async ({ page }) => {
    await page.goto(`/parts/${board}`);
    await expect(page.locator("#verify")).toBeAttached();
    await expect(page.getByRole("link", { name: LINK })).toHaveCount(0);
  });
}
