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

test.describe("responsive readability", () => {
  for (const width of [360, 390, 768, 1024]) {
    for (const colorScheme of ["light", "dark"] as const) {
      test(`${width}px ${colorScheme}: readable labels and contained console panes`, async ({ page }, info) => {
        test.skip(info.project.name !== "desktop", "explicit viewport matrix");
        await page.setViewportSize({ width, height: width < 768 ? 844 : 1024 });
        await page.emulateMedia({ colorScheme });
        await open(page);
        await hydrated(page);
        const measurements = await page.evaluate(() => {
          const root = parseFloat(getComputedStyle(document.documentElement).fontSize);
          const minFont = root * 14 / 15;
          const selectors = ".home-card-name, .home-card-meta, .home-card .popularity-glance, .board-tile-name, .board-tile-count, .console-fw-text, .console-recipe-line, .console-leaders, .console-status, .console-live, .console-open-recipe";
          const small = [...document.querySelectorAll(`.home-console :is(${selectors})`)]
            .filter((el) => el.checkVisibility() && parseFloat(getComputedStyle(el).fontSize) < minFont - 0.01)
            .map((el) => ({ class: el.className, px: parseFloat(getComputedStyle(el).fontSize) }));
          const pane = document.querySelector(".flash-console")!.getBoundingClientRect();
          const outside = [...document.querySelectorAll(".console-fw, .console-recipe, .console-board, .console-leaders, .console-fw-text")]
            .filter((el) => {
              const r = el.getBoundingClientRect();
              return r.left < pane.left || r.right > pane.right || el.scrollWidth > el.clientWidth + 1;
            }).map((el) => el.className);
          const firmwareText = document.querySelector(".console-fw-text")!.getBoundingClientRect().width;
          return { small, outside, firmwareText, scrollWidth: document.documentElement.scrollWidth };
        });
        expect.soft(measurements.small, "labels use at least the 14px small-text token").toEqual([]);
        expect.soft(measurements.outside, "panes contain their content").toEqual([]);
        expect.soft(measurements.firmwareText, "firmware text is not squeezed beside the logo").toBeGreaterThanOrEqual(100);
        expect.soft(measurements.scrollWidth, "page fits the viewport").toBeLessThanOrEqual(width);
      });
    }
  }

  for (const width of [375, 768, 1024]) {
    test(`${width}px: long picker names stay framed at enlarged text size`, async ({ page }, info) => {
      test.skip(info.project.name !== "desktop", "explicit viewport matrix");
      await page.setViewportSize({ width, height: 1024 });
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.addInitScript(() => localStorage.setItem("esp-atlas:font-scale", "1.125"));
      await open(page);
      await hydrated(page);
      await page.locator(".console-slot select").evaluateAll((selects) => {
        for (const select of selects as HTMLSelectElement[]) {
          select.selectedOptions[0].textContent = "Long firmware and development board name";
        }
      });
      const bounds = await page.locator(".console-head").evaluate((head) => {
        const r = head.getBoundingClientRect();
        const overflow = [...head.querySelectorAll("select, .console-bracket, .console-wheel")].filter((el) => {
          const box = el.getBoundingClientRect();
          return box.left < r.left - 1 || box.right > r.right + 1;
        }).map((el) => el.getAttribute("class") || el.tagName);
        const brackets = [...head.querySelectorAll(".console-bracket")].map((el) => el.getBoundingClientRect().top);
        return { overflow, bracketRowDifferences: [brackets[1] - brackets[0], brackets[3] - brackets[2]] };
      });
      expect(bounds.overflow).toEqual([]);
      expect(bounds.bracketRowDifferences).toEqual([0, 0]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    });
  }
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

// The owner's phone (2026-12-06): 375 css px, DPR 3, A+ font scale 1.125, dark. The phone block kept the desktop comp's
// three columns: panes 67/83/117 px, text at 11.6 px, every line wrapping ("all tramped, misaligned"). The approved
// design stacks the panes as rows, frames both selects in one column, and keeps every console text at 0.75rem or more.
test.describe("the owner's phone", () => {
  test.use({ viewport: { width: 375, height: 812 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, colorScheme: "dark" });

  test("the owner's phone: 375 css px, font scale 1.125, dark", async ({ page }, info) => {
    test.skip(info.project.name !== "mobile", "phone layout");
    await page.addInitScript(() => {
      localStorage.setItem("esp-atlas:font-scale", "1.125");
      localStorage.setItem("theme", "dark");                       // next-themes' key
    });
    await open(page);
    await hydrated(page);
    const m = await page.evaluate(() => {
      const root = parseFloat(getComputedStyle(document.documentElement).fontSize);
      const rect = (el: Element) => el.getBoundingClientRect();
      // Rendered lines of an element's text: distinct tops of its text fragments (independent of line-height).
      const lines = (el: Element) => {
        const range = document.createRange();
        range.selectNodeContents(el);
        const tops = [...range.getClientRects()].filter((r) => r.width > 0).map((r) => Math.round(r.top));
        return tops.filter((t, i) => tops.findIndex((u) => Math.abs(u - t) <= 2) === i).length;
      };
      const consoleEl = document.querySelector(".flash-console")!;
      // Text people read: an element's own words or numbers (not the ▼ caret glyph, not the SVG wheel's asterisks).
      const small = [...consoleEl.querySelectorAll("*")]
        .filter((el) => !el.closest("svg") && el.checkVisibility()
          && [...el.childNodes].some((n) => n.nodeType === Node.TEXT_NODE && /[\p{L}\p{N}]/u.test(n.textContent!)))
        .map((el) => ({ el: `${el.tagName.toLowerCase()}.${el.className}`, px: parseFloat(getComputedStyle(el).fontSize) }))
        .filter((e) => e.px < 0.75 * root - 0.01);
      const selects = [...consoleEl.querySelectorAll(".console-slot select")]
        .map((s) => ({ left: Math.round(rect(s).left), border: getComputedStyle(s).borderTopWidth }));
      const action = consoleEl.querySelector("summary.flash-action-summary");
      return {
        root,
        cols: [...consoleEl.querySelectorAll(".console-col")].map((c) => ({ left: Math.round(rect(c).left), top: Math.round(rect(c).top) })),
        small,
        oneLine: [...consoleEl.querySelectorAll(".console-leaders li, .console-recipe-line")].filter((el) => el.checkVisibility())
          .map((el) => ({ text: el.textContent!.trim(), lines: lines(el) })).filter((e) => e.lines > 1),
        liveLines: lines(consoleEl.querySelector(".console-live")!),
        actionBottom: action ? Math.round(rect(action).bottom) : null,
        scrollWidth: document.documentElement.scrollWidth,
        selects,
      };
    });
    expect(m.root).toBeCloseTo(16.875, 2);                           // the A+ scale is applied
    // (a) the three panes stack: same left, each below the one before
    expect.soft(m.cols, "panes stack").toHaveLength(3);
    expect.soft(new Set(m.cols.map((c) => c.left)).size, "panes share a left edge").toBe(1);
    expect.soft(m.cols[0].top < m.cols[1].top && m.cols[1].top < m.cols[2].top, `pane tops increase ${JSON.stringify(m.cols)}`).toBe(true);
    // (b) no console text below 0.75rem
    expect.soft(m.small, "console text below 0.75rem").toEqual([]);
    // (c) each board leader and the recipe line fit on one line
    expect.soft(m.oneLine, "lines that wrap").toEqual([]);
    // (d) the live line takes at most three lines
    expect.soft(m.liveLines, "live line lines").toBeLessThanOrEqual(3);
    // (e) the flash action is in the first screen; no sideways scroll
    expect.soft(m.actionBottom, "flash action bottom").not.toBeNull();
    expect.soft(m.actionBottom!, "flash action bottom").toBeLessThanOrEqual(812);
    expect.soft(m.scrollWidth, "page width").toBeLessThanOrEqual(375);
    // (f) both selects in one column, both framed
    expect.soft(m.selects, "two selects").toHaveLength(2);
    expect.soft(new Set(m.selects.map((s) => s.left)).size, `selects share a left edge ${JSON.stringify(m.selects)}`).toBe(1);
    expect.soft(m.selects.map((s) => s.border), "select frames").toEqual(["1px", "1px"]);
  });
});
