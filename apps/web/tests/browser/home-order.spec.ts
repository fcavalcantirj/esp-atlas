import { test, expect, type Page } from "@playwright/test";

// site-360 leftovers S2 (owner-delegated 2026-11-29): the first page leads with what people use. Measured Oct 31 –
// Nov 28: 91% of search clicks land on firmware pages and the home's free text was used ~30 times in 28 days, yet on
// a phone the first "Run a firmware" card started at y=742 of an 844 px screen. The order is now: the headline, one
// compact search line, the cards, then the standfirst and a single link to the interactive atlas. Same strings.

const errors: string[] = [];
test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route(/google-analytics|googletagmanager/, (route) => route.abort());
});
test.afterEach(() => { expect(errors).toEqual([]); });

async function layout(page: Page) {
  await page.goto("/");
  await expect(page.locator("#examples-run-firmware")).toBeVisible();
  return page.evaluate(() => {
    const top = (el: Element | null) => (el ? el.getBoundingClientRect().top + scrollY : NaN);
    const prompt = document.querySelector(".intent-prompt");
    const card = document.querySelector("#examples-run-firmware")?.closest("section")?.querySelector("a[href^='/firmware/']");
    const standfirst = Array.from(document.querySelectorAll("main p")).find((p) => p.textContent?.startsWith("Every ESP32 SoC, module"));
    return {
      h1: top(document.querySelector("h1")),
      prompt: top(prompt),
      promptBottom: prompt ? prompt.getBoundingClientRect().bottom + scrollY : NaN,
      promptHeight: prompt ? prompt.getBoundingClientRect().height : NaN,
      shelf: top(document.querySelector("#examples-run-firmware")),
      card: top(card ?? null),
      standfirst: top(standfirst ?? null),
      atlas: Array.from(document.querySelectorAll("main a[href='/atlas']")).map((a) => a.textContent?.trim()),
      viewport: innerHeight,
    };
  });
}

test("the headline, then one compact search line, then the Run a firmware cards, then the standfirst", async ({ page }) => {
  const l = await layout(page);
  expect(l.h1).toBeLessThan(l.prompt);
  expect(l.promptBottom).toBeLessThanOrEqual(l.shelf);
  expect(l.promptHeight).toBeLessThanOrEqual(72);                  // one line: input and its button
  expect(l.shelf).toBeLessThan(l.standfirst);
  expect(l.card).toBeLessThan(l.viewport - 150);                   // a card is on screen, not just its edge
});

test("the search line keeps its accessible name and the interactive atlas is linked once", async ({ page }) => {
  const l = await layout(page);
  await expect(page.getByLabel("Tell me what you want to build or run…")).toBeVisible();
  expect(l.atlas).toEqual(["The interactive atlas"]);
});
