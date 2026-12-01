import { expect, test, type Page } from "@playwright/test";

// The newsletter (SPEC-monetization.md §4) end to end against a fake Resend (tests/fixtures/newsletter-provider.mjs on
// :8767): the form shows, a submit mails one confirmation link and stores nothing, the link subscribes the address to
// its board's topic and lands on the confirmed page, and a refused topic subscribes nobody. SHOTS_DIR saves screenshots.

const FAKE = "http://127.0.0.1:8767/__state";
type FakeState = { emails: { to: string[]; text: string }[]; contacts: { email: string; topics: { id: string; subscription: string }[] }[];
  topics: { id: string; name: string }[] };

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
  await signUp(page, email);
  expect((await state(page)).contacts.some((c) => c.email === email)).toBe(false);   // nothing stored before confirmation

  await page.goto(await linkFor(page, email));
  await expect(page).toHaveURL(/\/newsletter\/confirmed\?board=fixture-board&status=ok$/);
  await expect(page.getByRole("heading", { name: "Subscribed" })).toBeVisible();
  const s = await state(page);
  const topic = s.topics.find((t) => t.name === "board:fixture-board")!;
  expect(s.contacts.find((c) => c.email === email)?.topics).toEqual([{ id: topic.id, subscription: "opt_in" }]);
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

test("a topic the provider refuses subscribes nobody and the page says so", async ({ page }, info) => {
  const email = `lonely-${info.project.name}@example.com`;
  const seen = analytics(page);
  await page.goto("/parts/fixture-board-lonely");
  await signUp(page, email);
  await page.goto(await linkFor(page, email));
  await expect(page).toHaveURL(/\/newsletter\/confirmed\?board=fixture-board-lonely&status=error$/);
  await expect(page.locator("main p[data-status='error']")).toContainText("nothing was stored");
  expect((await state(page)).contacts.some((c) => c.email === email)).toBe(false);
  expect(seen.some((e) => e.startsWith("[analytics] newsletter_confirmed"))).toBe(false);
});

test("a forged confirmation link subscribes nobody", async ({ page }) => {
  await page.goto("/api/newsletter/confirm?t=forged.token");
  await expect(page).toHaveURL(/\/newsletter\/confirmed\?status=invalid$/);
});
