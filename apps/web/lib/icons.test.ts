// The site's icons carry the esp-atlas mark (components/SiteHeader.tsx .site-logo-mark), never a scaffold default
// (2026-12-11: app/favicon.ico was still create-next-app's Vercel triangle, shown by Google beside every result).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const APP = join(import.meta.dirname, "..", "app");
const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

function pngSize(png: Buffer): [number, number] {
  assert.ok(png.subarray(0, 8).equals(PNG_SIGNATURE), "not a PNG");
  assert.equal(png.subarray(12, 16).toString("ascii"), "IHDR");
  return [png.readUInt32BE(16), png.readUInt32BE(20)];
}

test("favicon.ico holds the mark at 16, 32 and 48 px, each entry a PNG of its stated size", () => {
  const ico = readFileSync(join(APP, "favicon.ico"));
  assert.equal(ico.readUInt16LE(0), 0, "ICO reserved field");
  assert.equal(ico.readUInt16LE(2), 1, "ICO type: icon");
  const count = ico.readUInt16LE(4);
  const sizes: number[] = [];
  for (let i = 0; i < count; i++) {
    const at = 6 + 16 * i;
    const w = ico.readUInt8(at) || 256;
    const h = ico.readUInt8(at + 1) || 256;
    const bytes = ico.readUInt32LE(at + 8);
    const offset = ico.readUInt32LE(at + 12);
    assert.deepEqual(pngSize(ico.subarray(offset, offset + bytes)), [w, h], `entry ${i}`);
    sizes.push(w);
  }
  assert.deepEqual(sizes.sort((a, b) => a - b), [16, 32, 48]);
});

test("icon.svg is the mark on its tile: the triangle with its three nodes and the accent dot", () => {
  const svg = readFileSync(join(APP, "icon.svg"), "utf8");
  assert.match(svg, /^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg" viewBox="0 0 64 64">/);
  assert.ok(svg.includes('d="M16 4 3 29h26L16 4Z"'), "the triangle of .site-logo-mark");
  assert.ok(svg.includes('d="M13.5 1.5h5v5h-5zM.5 26.5h5v5h-5zM26.5 26.5h5v5h-5z"'), "its three nodes");
  assert.match(svg, /<circle cx="16" cy="21" r="[\d.]+" fill="#ff7648"\/>/);
  assert.ok(!svg.includes("<text"), "no emoji or text glyph");
  assert.ok(svg.trimEnd().endsWith("</svg>"));
});

test("apple-icon.png is a 180 px PNG", () => {
  assert.deepEqual(pngSize(readFileSync(join(APP, "apple-icon.png"))), [180, 180]);
});
