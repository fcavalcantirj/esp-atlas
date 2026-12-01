import { test } from "node:test";
import assert from "node:assert/strict";
import { affiliateEnvName, applyAffiliate, buyLinks, type BuyEntry } from "./buy.ts";

// SPEC-monetization.md §2. Affiliate tags are the owner's accounts, read from server env per store domain; without one
// the link is the maker's plain product page and carries no "affiliate link" label.
const ADA = "https://www.adafruit.com/product/5477";
const entry = (url: string, vendor = "Adafruit"): BuyEntry => ({
  vendor, url, kind: "maker-store", proof: "cited-product-page", evidence: { cited_url: url }, verified: "2026-11-30",
});

test("the env variable is named after the store's registrable domain", () => {
  assert.equal(affiliateEnvName(ADA), "AFFILIATE_ADAFRUIT_COM");
  assert.equal(affiliateEnvName("https://shop.m5stack.com/products/x"), "AFFILIATE_M5STACK_COM");
  assert.equal(affiliateEnvName("https://lilygo.cc/products/t-embed"), "AFFILIATE_LILYGO_CC");
  assert.equal(affiliateEnvName("https://www.example.co.uk/p/1"), "AFFILIATE_EXAMPLE_CO_UK");
  assert.equal(affiliateEnvName("not a url"), null);
});

test("no tag: the plain link, not an affiliate link", () => {
  assert.deepEqual(applyAffiliate(ADA, undefined), { href: ADA, affiliate: false });
  assert.deepEqual(applyAffiliate(ADA, "  "), { href: ADA, affiliate: false });
});

test("a query-string tag is appended", () => {
  assert.deepEqual(applyAffiliate(ADA, "ref=abc123"), { href: `${ADA}?ref=abc123`, affiliate: true });
  assert.deepEqual(applyAffiliate(ADA, "?ref=abc&src=esp-atlas"), { href: `${ADA}?ref=abc&src=esp-atlas`, affiliate: true });
});

test("a {url} template wraps the encoded product URL", () => {
  const got = applyAffiliate(ADA, "https://track.example.net/r?id=7&u={url}");
  assert.deepEqual(got, { href: `https://track.example.net/r?id=7&u=${encodeURIComponent(ADA)}`, affiliate: true });
});

test("a tag that does not make a safe https link leaves the plain link", () => {
  for (const bad of ["javascript:alert(1)//{url}", "http://track.example.net/?u={url}", "{url}", "=x", "ref", "a=b c"]) {
    assert.deepEqual(applyAffiliate(ADA, bad), { href: ADA, affiliate: false }, bad);
  }
});

test("buyLinks reads each store's own variable and keeps the entry's vendor and kind", () => {
  const env = { AFFILIATE_ADAFRUIT_COM: "ref=abc" } as Record<string, string | undefined>;
  const links = buyLinks([entry(ADA), entry("https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html", "Seeed Studio")], env);
  assert.deepEqual(links, [
    { vendor: "Adafruit", kind: "maker-store", host: "www.adafruit.com", href: `${ADA}?ref=abc`, affiliate: true },
    { vendor: "Seeed Studio", kind: "maker-store", host: "www.seeedstudio.com",
      href: "https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html", affiliate: false },
  ]);
});

test("buyLinks drops anything that is not an https link", () => {
  assert.deepEqual(buyLinks([entry("javascript:alert(1)"), entry("http://www.adafruit.com/product/1")], {}), []);
  assert.deepEqual(buyLinks(undefined, {}), []);
});
