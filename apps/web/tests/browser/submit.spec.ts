import { expect, test } from "@playwright/test";

test("submission widget requests the server's action and sends its returned token", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  // No live challenge or GitHub request: exercise the actual client with a synthetic widget.
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.href === "https://challenges.cloudflare.com/turnstile/v0/api.js") {
      return route.fulfill({ contentType: "text/javascript", body: `
        window.turnstile = {
          render(el, options) {
            el.dataset.action = String(options.action);
            el.dataset.sitekey = options.sitekey;
            options.callback("synthetic-widget-token");
            return "synthetic-widget";
          },
          reset() {}
        };
      ` });
    }
    if (url.hostname !== "127.0.0.1") return route.abort();
    if (url.pathname === "/api/submit") {
      expect(route.request().method()).toBe("POST");
      expect(route.request().postDataJSON()).toEqual({
        repo: "https://github.com/example/firmware", boards: "", turnstile: "synthetic-widget-token",
      });
      return route.fulfill({ json: { issue_url: "https://github.com/example/catalog/issues/1", issue: 1, existing: false } });
    }
    return route.continue();
  });
  await page.goto("/submit");
  await expect(page.locator(".turnstile-slot")).toHaveAttribute("data-action", "submit");
  await expect(page.locator(".turnstile-slot")).toHaveAttribute("data-sitekey", "playwright-only-widget-key");
  await page.getByLabel("GitHub repository URL").fill("https://github.com/example/firmware");
  await page.getByRole("button", { name: "Submit", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Submitted — tracked at");
  await expect(page.getByRole("link", { name: "issue #1", exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});
