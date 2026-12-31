import { test, expect, type Page } from "@playwright/test";

// flash_outcome stayed at 0 (2026-11-28): esp-web-tools 10.4.0 opens no install dialog when the Web Serial port
// picker is cancelled, so nothing after flash_connect was ever reported. Web Serial is faked here (no device is
// touched); the real esp-web-tools 10.4.0 bundle loads from unpkg exactly as in production.
type Mode = "port" | "cancel";

async function fakeSerial(page: Page, mode: Mode) {
  await page.addInitScript((m: Mode) => {
    const port = {
      readable: new ReadableStream({ start() {} }),
      writable: new WritableStream({ write() {} }),
      async open() {}, async close() {}, async setSignals() {},
      getInfo() { return { usbVendorId: 0x303a, usbProductId: 0x1001 }; },
      addEventListener() {}, removeEventListener() {},
    };
    const serial = {
      async requestPort() {
        if (m === "cancel") throw new DOMException("No port selected by the user.", "NotFoundError");
        return port;
      },
      async getPorts() { return []; }, addEventListener() {}, removeEventListener() {},
    };
    Object.defineProperty(Navigator.prototype, "serial", { get: () => serial, configurable: true });
  }, mode);
}

/** The analytics calls the page made, read from track()'s dev console line ("[analytics]", name, params). */
function analytics(page: Page): string[] {
  const seen: string[] = [];
  page.on("console", (msg) => { if (msg.text().startsWith("[analytics] flash_")) seen.push(msg.text().replace(/\s+/g, " ")); });
  return seen;
}

async function connect(page: Page) {
  await page.goto("/parts/fixture-board");
  await page.locator("summary.flash-action-summary").first().click();
  await page.getByText("I understand — enable the flash button").click();
  await page.getByRole("button", { name: "Connect and flash" }).click();
}

const errors: string[] = [];
test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route(/google-analytics|googletagmanager/, (route) => route.abort());
});
test.afterEach(() => { expect(errors).toEqual([]); });

test("a picked port opens the install dialog, and closing it reports the outcome", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "Web Serial flashing is desktop-only");
  const seen = analytics(page);
  await fakeSerial(page, "port");
  await connect(page);
  const dialog = page.locator("ewt-install-dialog");
  await expect(dialog).toBeAttached();
  await expect.poll(() => seen.some((e) => e.startsWith("[analytics] flash_dialog {recipe_id: fixture-board__fixture-00"))).toBe(true);
  // Attached before its custom element upgrades: wait for the dialog it renders, then close it as a user would.
  await expect.poll(() => dialog.evaluate((el) => Boolean(el.shadowRoot?.querySelector("ew-dialog")))).toBe(true);
  await dialog.evaluate((el) => (el.shadowRoot!.querySelector("ew-dialog") as unknown as { close(): void }).close());
  await expect(dialog).not.toBeAttached();
  await expect.poll(() => seen.find((e) => e.startsWith("[analytics] flash_outcome"))).toContain("result: not_started");
  // Closed before anything was written: the same recovery panel, with its own trigger.
  await expect(page.getByRole("region", { name: "Connection troubleshooter" })).toBeVisible();
  await expect.poll(() => seen.find((e) => e.startsWith("[analytics] flash_help_shown"))).toContain("trigger: not_started");
});

test("a cancelled port picker is reported as its own outcome", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "Web Serial flashing is desktop-only");
  const seen = analytics(page);
  await fakeSerial(page, "cancel");
  await connect(page);
  await expect.poll(() => seen.find((e) => e.startsWith("[analytics] flash_outcome"))).toContain("result: no_port, stage: port_picker");
  expect(seen.some((e) => e.startsWith("[analytics] flash_dialog"))).toBe(false);
});

// plans/2026-12-31-flash-noport: half of all attempts died at the picker in esp-web-tools' bare "no port selected"
// dialog. The rail now warns calmly before connecting and replaces that dead end with the /debug troubleshooter.
test("the ready rail shows the pre-connect checklist above the button", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "Web Serial flashing is desktop-only");
  await page.goto("/parts/fixture-board");
  await page.locator("summary.flash-action-summary").first().click();
  const checklist = page.getByRole("list", { name: "Before you connect" });
  await expect(checklist).toBeVisible();
  await expect(checklist.getByRole("listitem")).toHaveText([
    "Use a data USB cable (many are charge-only).",
    "Close Arduino IDE / other serial monitors.",
    /hold BOOT while connecting only if it fails to enter download mode/,
  ]);
});

test("a cancelled picker opens the recovery panel, prefilled with the board, and Try again reconnects", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "Web Serial flashing is desktop-only");
  const seen = analytics(page);
  await fakeSerial(page, "cancel");
  await connect(page);
  const panel = page.getByRole("region", { name: "Connection troubleshooter" });
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("heading")).toHaveText("Your board didn't show up in the list");
  await expect(panel.getByLabel("My board")).toHaveValue("fixture-board");
  await expect(panel).toContainText("Hold FIXTURE-BOOT, tap RESET");   // the board's cited sequence (fixture /boards/boot)
  await expect(page.locator("ewt-no-port-picked-dialog")).not.toBeAttached();   // the dead end is replaced
  await expect.poll(() => seen.find((e) => e.startsWith("[analytics] flash_help_shown")))
    .toBe("[analytics] flash_help_shown {recipe_id: fixture-board__fixture-00, trigger: no_port}");
  await panel.getByRole("button", { name: "Try again" }).click();
  await expect.poll(() => seen.find((e) => e.startsWith("[analytics] flash_retry"))).toBe("[analytics] flash_retry {recipe_id: fixture-board__fixture-00}");
  // The same connect ran again: a second flash_connect and a second no_port outcome, and the panel is back.
  await expect.poll(() => seen.filter((e) => e.startsWith("[analytics] flash_connect")).length).toBe(2);
  await expect.poll(() => seen.filter((e) => e.startsWith("[analytics] flash_outcome")).length).toBe(2);
  await expect(panel).toBeVisible();
});
