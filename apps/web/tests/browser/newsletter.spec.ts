import { expect, test, type Page, type TestInfo } from "@playwright/test";
import { subscriberId } from "../../lib/newsletter/store";
import { signUnsubscribeToken } from "../../lib/newsletter/token";

// The newsletter (SPEC-monetization.md §4) end to end against a fake Resend and a fake Upstash store
// (tests/fixtures/newsletter-provider.mjs on :8767): the form shows, a submit mails one confirmation link and stores
// nothing, the link stores the subscriber (sealed, under an HMAC id) and lands on the confirmed page, and the
// unsubscribe page's one button removes that board. SHOTS_DIR saves screenshots.

const FAKE = "http://127.0.0.1:8767/__state";
const SECRET = "playwright-only-secret-0123456789";       // playwright.config.ts NEWSLETTER_SIGNING_SECRET
type FakeState = { emails: { to: string[]; text: string }[]; strings: Record<string, string>; sets: Record<string, string[]> };

function analytics(page: Page): string[] {
  const seen: string[] = [];
  page.on("console", (msg) => { if (msg.text().startsWith("[analytics] newsletter_")) seen.push(msg.text().replace(/\s+/g, " ")); });
  return seen;
}

async function state(page: Page): Promise<FakeState> {
  return (await page.request.get(FAKE)).json();
}

async function signUp(page: Page, email: string) {
  const form = page.locator("section.newsletter form");
  await form.getByRole("textbox", { name: "Email" }).fill(email);
  await form.getByRole("checkbox").check();
  await form.getByRole("button", { name: "Subscribe" }).click();
  await expect(page.locator("section.newsletter .newsletter-done")).toContainText("Check your inbox");
}

async function linkFor(page: Page, email: string): Promise<string> {
  const mail = (await state(page)).emails.find((m) => m.to.includes(email));
  expect(mail, `a confirmation email to ${email}`).toBeTruthy();
  return /(http:\/\/127\.0\.0\.1:4186\/api\/newsletter\/confirm\?t=\S+)/.exec(mail!.text)![1];
}

const errors: string[] = [];
test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route(/google-analytics|googletagmanager/, (route) => route.abort());
});
test.afterEach(() => { expect(errors).toEqual([]); });

test("board page: sign up, confirm by the emailed link, land subscribed", async ({ page }, info) => {
  const email = `board-${info.project.name}@example.com`;
  const seen = analytics(page);
  await page.goto("/parts/fixture-board");
  const section = page.locator("section.newsletter");
  await expect(section.getByRole("heading", { name: "New firmware for Fixture board" })).toBeVisible();
  await section.scrollIntoViewIfNeeded();
  if (process.env.SHOTS_DIR) {
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await section.screenshot({ path: `${process.env.SHOTS_DIR}/m2-signup-${info.project.name}-${scheme}.png` });
    }
  }
  const id = subscriberId(email, SECRET);
  await signUp(page, email);
  expect((await state(page)).sets["nl:b:fixture-board"] ?? []).not.toContain(id);   // nothing stored before confirmation

  await page.goto(await linkFor(page, email));
  await expect(page).toHaveURL(/\/newsletter\/confirmed\?board=fixture-board&status=ok$/);
  await expect(page.getByRole("heading", { name: "Subscribed" })).toBeVisible();
  const s = await state(page);
  expect(s.sets["nl:b:fixture-board"]).toContain(id);
  expect(s.strings[`nl:e:${id}`]).toBeTruthy();
  expect(Object.values(s.strings).some((v) => v.includes(email))).toBe(false);
  await expect.poll(() => seen).toEqual([
    "[analytics] newsletter_shown {part_id: fixture-board, surface: board}",
    "[analytics] newsletter_signup {part_id: fixture-board, surface: board}",
    "[analytics] newsletter_confirmed {part_id: fixture-board}",
  ]);
});

// The fixture firmware has a recipe for one board, so its form names that board (no board select).
test("firmware page: the signup offers that firmware's board", async ({ page }, info) => {
  const email = `firmware-${info.project.name}@example.com`;
  const seen = analytics(page);
  await page.goto("/firmware/fixture-00");
  const section = page.locator("section.newsletter");
  await expect(section.getByRole("heading", { name: "New firmware for Fixture board" })).toBeVisible();
  await signUp(page, email);
  expect((await state(page)).emails.filter((m) => m.to.includes(email))).toHaveLength(1);
  await expect.poll(() => seen).toEqual([
    "[analytics] newsletter_shown {part_id: fixture-board, surface: firmware}",
    "[analytics] newsletter_signup {part_id: fixture-board, surface: firmware}",
  ]);
});

test("the unsubscribe link opens a one-button page; only the button unsubscribes", async ({ page }, info) => {
  const email = `leave-${info.project.name}@example.com`;
  const id = subscriberId(email, SECRET);
  await page.goto("/parts/fixture-board");
  await signUp(page, email);
  await page.goto(await linkFor(page, email));
  await expect(page).toHaveURL(/status=ok$/);
  const token = signUnsubscribeToken({ id, board: "fixture-board" }, SECRET);

  await page.goto(`/api/newsletter/unsubscribe?t=${token}`);                 // a GET (a link scanner) changes nothing
  await expect(page).toHaveURL(/\/newsletter\/unsubscribe\?t=/);
  expect((await state(page)).sets["nl:b:fixture-board"]).toContain(id);
  if (process.env.SHOTS_DIR) await page.screenshot({ path: `${process.env.SHOTS_DIR}/m2-unsubscribe-${info.project.name}.png` });

  await page.getByRole("button", { name: "Unsubscribe" }).click();
  await expect(page).toHaveURL(/\/newsletter\/confirmed\?board=fixture-board&status=unsubscribed$/);
  await expect(page.getByRole("heading", { name: "Unsubscribed" })).toBeVisible();
  const s = await state(page);
  expect(s.sets["nl:b:fixture-board"] ?? []).not.toContain(id);
  expect(s.strings[`nl:e:${id}`]).toBeUndefined();
});

test("a forged unsubscribe token removes nobody", async ({ page }) => {
  const before = await state(page);
  await page.goto("/newsletter/unsubscribe?t=forged.token");
  await page.getByRole("button", { name: "Unsubscribe" }).click();
  await expect(page).toHaveURL(/\/newsletter\/confirmed\?status=invalid$/);
  expect((await state(page)).sets).toEqual(before.sets);
});

// The top call to action (SPEC-monetization.md §4, owner 2026-12-01): in the page flow and above the fold at 390x844 and
// 1440x900, before Specifications; a click scrolls to the form, focuses its first field and fires newsletter_cta_click.
async function firstScreen(page: Page, info: TestInfo) {
  if (info.project.name === "desktop") await page.setViewportSize({ width: 1440, height: 900 });
}

async function expectAboveTheFoldInFlow(page: Page) {
  const cta = page.locator(".newsletter-cta");
  await expect(cta).toBeVisible();
  const box = (await cta.boundingBox())!;
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  expect(box.y + box.height).toBeLessThanOrEqual(page.viewportSize()!.height);
  expect(await cta.evaluate((el) => getComputedStyle(el).position)).toBe("static");
  return cta;
}

test("board page: the top CTA sits above the fold and jumps to the form, which still subscribes", async ({ page }, info) => {
  await firstScreen(page, info);
  const seen = analytics(page);
  await page.goto("/parts/fixture-board");
  const cta = await expectAboveTheFoldInFlow(page);
  await expect(cta).toContainText("Get new firmware for Fixture board by email");
  expect(await cta.evaluate((el) => {
    const specs = document.querySelector('section[aria-label="Specifications"]');
    return !!specs && Boolean(el.compareDocumentPosition(specs) & Node.DOCUMENT_POSITION_FOLLOWING);
  })).toBe(true);
  if (process.env.SHOTS_DIR) {
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.screenshot({ path: `${process.env.SHOTS_DIR}/m2-cta-${info.project.name}-${scheme}.png` });
    }
  }
  const link = cta.getByRole("link", { name: "Subscribe" });
  await expect(link).toHaveAttribute("href", "#newsletter");
  await expect(link).toHaveAccessibleDescription("Get new firmware for Fixture board by email");
  await link.click();
  const email = page.locator("section.newsletter").getByRole("textbox", { name: "Email" });
  await expect(email).toBeFocused();
  await expect(email).toBeInViewport();
  await expect.poll(() => seen).toContain("[analytics] newsletter_cta_click {part_id: fixture-board, surface: board}");
  await signUp(page, `cta-${info.project.name}@example.com`);
  expect((await state(page)).emails.filter((m) => m.to.includes(`cta-${info.project.name}@example.com`))).toHaveLength(1);
});

test("the CTA's jump is instant under prefers-reduced-motion and smooth otherwise", async ({ page }, info) => {
  await firstScreen(page, info);
  await page.goto("/parts/fixture-board");
  await expect(page.locator(".newsletter-cta")).toBeVisible();
  // Read the scroll position in the same task as the click: an instant jump has already moved, a smooth one has not.
  const jump = () => page.evaluate(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
    document.querySelector<HTMLAnchorElement>(".newsletter-cta a")!.click();
    return window.scrollY;
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  expect(await jump()).toBeGreaterThan(0);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  expect(await jump()).toBe(0);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
  await expect(page.locator("section.newsletter").getByRole("textbox", { name: "Email" })).toBeFocused();
});

test("firmware page: the top CTA sits under the lead line and focuses the form", async ({ page }, info) => {
  await firstScreen(page, info);
  const seen = analytics(page);
  await page.goto("/firmware/fixture-00");
  const cta = await expectAboveTheFoldInFlow(page);
  await expect(cta).toContainText("Get new firmware for Fixture board by email");
  await cta.getByRole("link", { name: "Subscribe" }).click();
  await expect(page.locator("section.newsletter").getByRole("textbox", { name: "Email" })).toBeFocused();
  await expect.poll(() => seen).toContain("[analytics] newsletter_cta_click {part_id: fixture-board, surface: firmware}");
});

// The consent box (SPEC-monetization.md §4, owner 2026-12-02) starts unticked and ticks itself only on the visitor's own
// action: the top CTA's click or typing in the email field. It stays visible, and an untick sticks: more typing never
// ticks it again, nor does another CTA click, and with a valid address the form then refuses to submit for the box alone.
function consentParts(page: Page) {
  const form = page.locator("section.newsletter form");
  return { form, email: form.getByRole("textbox", { name: "Email" }), box: form.getByRole("checkbox") };
}

function ctaSubscribe(page: Page) {
  return page.locator(".newsletter-cta").getByRole("link", { name: "Subscribe" });
}

async function expectUntickSticks(page: Page, retrigger: () => Promise<void>) {
  const { form, email, box } = consentParts(page);
  await box.uncheck();
  await expect(box).not.toBeChecked();
  await retrigger();
  await expect(box).not.toBeChecked();
  await email.fill("reader@example.com");
  await expect(box).not.toBeChecked();
  expect(await email.evaluate((el) => (el as HTMLInputElement).validity.valid)).toBe(true);
  expect(await box.evaluate((el) => (el as HTMLInputElement).validity.valueMissing)).toBe(true);
  expect(await form.evaluate((f) => (f as HTMLFormElement).checkValidity())).toBe(false);
}

test("typing in the email field ticks the consent box; an untick sticks", async ({ page }) => {
  await page.goto("/parts/fixture-board");
  const { email, box } = consentParts(page);
  await expect(box).toBeVisible();
  await expect(box).not.toBeChecked();
  await email.pressSequentially("a");
  await expect(box).toBeChecked();
  await expect(box).toBeVisible();
  await expectUntickSticks(page, () => email.pressSequentially("more"));
});

test("the top CTA's Subscribe ticks the consent box; an untick sticks", async ({ page }, info) => {
  await firstScreen(page, info);
  await page.goto("/parts/fixture-board");
  const { box } = consentParts(page);
  await expect(box).not.toBeChecked();
  await ctaSubscribe(page).click();
  await expect(box).toBeChecked();
  await expect(box).toBeVisible();
  await expectUntickSticks(page, () => ctaSubscribe(page).click());
});

test("a forged confirmation link subscribes nobody", async ({ page }) => {
  await page.goto("/api/newsletter/confirm?t=forged.token");
  await expect(page).toHaveURL(/\/newsletter\/confirmed\?status=invalid$/);
});
