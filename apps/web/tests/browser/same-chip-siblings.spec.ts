import { test, expect } from "@playwright/test";

// site-360 leftovers S4 (2026-11-29): a board with no firmware recipe links other boards on the same chip that have
// some, as navigation only. The section says they are other boards and never claims firmware runs on this one.
const HEADING = "Boards with the same chip that have firmware";
const NO_CLAIM = /compatible|runs on|works with/i;

test.beforeEach(async ({ page }) => { await page.route(/google-analytics|googletagmanager/, (route) => route.abort()); });

test("a zero-recipe board lists its same-chip siblings as links, with the no-claim line", async ({ page }) => {
  await page.goto("/parts/fixture-board-lonely");
  const section = page.locator(".board-siblings");
  await expect(section.getByRole("heading", { name: HEADING })).toBeVisible();
  await expect(section).toContainText("Firmware listed there is for those boards, not verified on this one.");
  await expect(section.getByRole("link", { name: "Fixture board" })).toHaveAttribute("href", "/parts/fixture-board");
  expect(await section.innerText()).not.toMatch(NO_CLAIM);
  await expect(page.locator(".board-firmware")).toContainText("No firmware recipes yet");
});

test("a board alone on its chip shows no sibling section", async ({ page }) => {
  await page.goto("/parts/fixture-board-alone");
  await expect(page.locator(".board-firmware")).toContainText("No firmware recipes yet");
  await expect(page.getByRole("heading", { name: HEADING })).toHaveCount(0);
});
