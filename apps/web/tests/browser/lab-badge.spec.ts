import { test, expect } from "@playwright/test";

// The hardware lab's badge (docs/handovers/2026-11-30-jr-hardware-lab, S4): "REAL TESTED BY ATLAS JR" on the exact
// version the lab booted, naming version, board and date and linking the boot log; never on a recipe without a cited
// `tested: boots`. Screenshots (light/dark, 390x844 and 1440x900) go to LAB_BADGE_SHOTS when it is set.
const SHOTS = process.env.LAB_BADGE_SHOTS;
const LOG = /^https:\/\/raw\.githubusercontent\.com\/fcavalcantirj\/esp-atlas\/a{40}\/docs\/lab\//;

test.beforeEach(async ({ page }) => { await page.route(/google-analytics|googletagmanager/, (route) => route.abort()); });

test("a lab-tested recipe row carries the glowing badge with version, board and date, linking the log", async ({ page }) => {
  await page.goto("/parts/fixture-board-lab");
  const badge = page.locator(".recipe-row > .lab-badge");
  await expect(badge).toHaveCount(1);
  await expect(page.locator(".flash-panel .lab-badge")).toHaveCount(1);       // and in the row's flash panel
  await expect(badge.locator(".lab-badge__mark")).toHaveText("REAL TESTED BY ATLAS JR");
  await expect(badge.locator(".lab-badge__detail")).toHaveText("v1.9.0 · Fixture board lab · 2026-12-01");
  await expect(badge).toHaveAttribute("href", LOG);
  await expect(badge).toHaveAttribute("aria-label", /version 1\.9\.0 booted on Fixture board lab on 2026-12-01/);
});

test("a recipe without a lab fact shows no badge", async ({ page }) => {
  await page.goto("/parts/fixture-board");
  await expect(page.locator(".recipe-row")).not.toHaveCount(0);
  await expect(page.locator(".lab-badge")).toHaveCount(0);
});

for (const [w, h] of [[390, 844], [1440, 900]] as const) {
  for (const scheme of ["light", "dark"] as const) {
    test(`screenshot ${w}x${h} ${scheme}`, async ({ page }) => {
      test.skip(!SHOTS, "LAB_BADGE_SHOTS not set");
      await page.setViewportSize({ width: w, height: h });
      await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
      await page.goto("/parts/fixture-board-lab");
      const row = page.locator(".recipe-row").first();
      await row.scrollIntoViewIfNeeded();
      await expect(page.locator(".recipe-row > .lab-badge")).toBeVisible();
      const box = await page.locator(".recipe-row > .lab-badge").boundingBox();
      expect(box && box.x + box.width).toBeLessThanOrEqual(w);   // never past the viewport on a phone
      await page.screenshot({ path: `${SHOTS}/lab-badge-${w}x${h}-${scheme}.png` });
    });
  }
}
