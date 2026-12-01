import { expect, test, type Page } from "@playwright/test";

// Donations (SPEC-monetization.md §3) against the fixture servers: next.config.ts reads the repo's real
// .github/FUNDING.yml, so the footer (every page) and the firmware page's closing line link GitHub Sponsors and Ko-fi,
// and each click fires donate_click with its link_type and surface. The "no FUNDING key, no link" side is
// lib/donate.test.ts. SHOTS_DIR=<dir> also saves screenshots.

const SPONSORS = "https://github.com/sponsors/fcavalcantirj";
const KOFI = "https://ko-fi.com/fcavalcantirj";

function analytics(page: Page): string[] {
  const seen: string[] = [];
  page.on("console", (msg) => { if (msg.text().startsWith("[analytics] donate_click")) seen.push(msg.text().replace(/\s+/g, " ")); });
  return seen;
}

const errors: string[] = [];
test.beforeEach(async ({ page, context }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route(/google-analytics|googletagmanager/, (route) => route.abort());
  await context.route(/github\.com\/sponsors|ko-fi\.com/, (route) => route.fulfill({ body: "donate", contentType: "text/html" }));
});
test.afterEach(() => { expect(errors).toEqual([]); });

async function shoot(page: Page, locator: ReturnType<Page["locator"]>, name: string, project: string) {
  if (!process.env.SHOTS_DIR) return;
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await locator.scrollIntoViewIfNeeded();
    await locator.screenshot({ path: `${process.env.SHOTS_DIR}/m3-${name}-${project}-${scheme}.png` });
  }
}

test("the footer links both donation pages and reports the click", async ({ page }, info) => {
  const seen = analytics(page);
  await page.goto("/");
  const contribute = page.locator("footer section[aria-labelledby='footer-contribute']");
  const sponsor = contribute.getByRole("link", { name: "Sponsor on GitHub" });
  const kofi = contribute.getByRole("link", { name: "Support on Ko-fi" });
  await expect(sponsor).toHaveAttribute("href", SPONSORS);
  await expect(kofi).toHaveAttribute("href", KOFI);
  await shoot(page, contribute, "footer", info.project.name);
  const popup = page.waitForEvent("popup");
  await sponsor.click();
  await (await popup).close();
  await expect.poll(() => seen).toEqual(["[analytics] donate_click {link_type: github_sponsors, surface: footer}"]);
});

test("the firmware page closes with both links and reports the click", async ({ page }, info) => {
  const seen = analytics(page);
  await page.goto("/firmware/fixture-00");
  const line = page.locator("main p.donate-inline");
  await expect(line.getByRole("link", { name: "GitHub Sponsors" })).toHaveAttribute("href", SPONSORS);
  const kofi = line.getByRole("link", { name: "Ko-fi" });
  await expect(kofi).toHaveAttribute("href", KOFI);
  await shoot(page, line, "firmware", info.project.name);
  const popup = page.waitForEvent("popup");
  await kofi.click();
  await (await popup).close();
  await expect.poll(() => seen).toEqual(["[analytics] donate_click {link_type: kofi, surface: firmware}"]);
});
