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
});

test("a cancelled port picker is reported as its own outcome", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "Web Serial flashing is desktop-only");
  const seen = analytics(page);
  await fakeSerial(page, "cancel");
  await connect(page);
  await expect(page.locator("ewt-no-port-picked-dialog")).toBeAttached();
  await expect.poll(() => seen.find((e) => e.startsWith("[analytics] flash_outcome"))).toContain("result: no_port, stage: port_picker");
  expect(seen.some((e) => e.startsWith("[analytics] flash_dialog"))).toBe(false);
});
