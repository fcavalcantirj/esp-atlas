import { strict as assert } from "node:assert";
import { test } from "node:test";
import { firmwareMark, monogram } from "./firmware-mark.ts";

const SHA = "2b6ba4d" + "0".repeat(33);

test("a pinned repository image or an allowlisted site image is drawn as an image; SVG skips the optimizer", () => {
  const raster = { kind: "readme-image", url: `https://raw.githubusercontent.com/o/r/${SHA}/media/banner.jpg`, sha: SHA };
  assert.deepEqual(firmwareMark("Bruce", raster), { type: "image", src: raster.url, unoptimized: false, alt: "Bruce logo" });
  const svg = { kind: "file", url: `https://raw.githubusercontent.com/o/r/${SHA}/logo.svg`, sha: SHA };
  assert.equal((firmwareMark("X", svg) as { unoptimized: boolean }).unoptimized, true);
  const site = { kind: "site", url: "https://bruce.computer/img/bruce.png", sha256: "a".repeat(64) };
  assert.equal(firmwareMark("Bruce", site).type, "image");
});

test("an emoji is text with the project's name; nothing, or anything unreadable, is a monogram", () => {
  assert.deepEqual(firmwareMark("Fennek", { kind: "emoji", emoji: "🦊", sha: SHA }), { type: "emoji", text: "🦊", label: "Fennek" });
  assert.deepEqual(firmwareMark("ESP32 Marauder", null), { type: "monogram", text: "EM" });
  assert.equal(firmwareMark("X", { kind: "file", url: "http://insecure.example/logo.png" }).type, "monogram");
  assert.equal(firmwareMark("X", { kind: "file", url: "https://raw.githubusercontent.com/o/r/main/logo.png" }).type, "monogram");
  assert.equal(monogram("picoware"), "P");
  assert.equal(monogram("Flipper Zero Meets Cardputers"), "FZ");
  assert.equal(monogram("M5Stick-NEMO"), "MN");
});
