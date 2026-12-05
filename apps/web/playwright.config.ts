import { defineConfig } from "@playwright/test";

// Deterministic UI regression server: no inference, hardware, or production analytics.
export default defineConfig({
  testDir: "./tests/browser",
  fullyParallel: false,
  workers: 1,
  timeout: 30_000,
  use: {
    baseURL: "http://127.0.0.1:4186",
    channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 1000 } } },
    { name: "mobile", use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
  ],
  webServer: [
    { command: "node tests/fixtures/api-server.mjs", url: "http://127.0.0.1:8766/status" },
    // A fake Resend and a fake Upstash store for the newsletter (SPEC-monetization.md §4); the keys, signing secret and
    // sender below are test-only.
    { command: "node tests/fixtures/newsletter-provider.mjs", url: "http://127.0.0.1:8767/__state" },
    {
      command: "npm run dev -- --webpack --hostname 127.0.0.1 --port 4186",
      url: "http://127.0.0.1:4186",
      timeout: 120_000,
      env: { API_INTERNAL_URL: "http://127.0.0.1:8766", NEXT_PUBLIC_API_URL: "http://127.0.0.1:8766", NEXT_PUBLIC_GA_ENABLED: "0",
        NEXT_PUBLIC_TURNSTILE_SITE_KEY: "playwright-only-widget-key",
        AFFILIATE_EXAMPLE_COM: "ref=esp-atlas-test",
        RESEND_API_KEY: "re_test_key", RESEND_API_BASE: "http://127.0.0.1:8767",
        NEWSLETTER_SIGNING_SECRET: "playwright-only-secret-0123456789", NEWSLETTER_FROM: "esp-atlas <news@example.com>",
        NEWSLETTER_SITE_URL: "http://127.0.0.1:4186",
        KV_REST_API_URL: "http://127.0.0.1:8767/kv", KV_REST_API_TOKEN: "kv_test_token" },
    },
  ],
});
