import { test } from "node:test";
import assert from "node:assert/strict";
import { parseBoardImages } from "./board-images.ts";
import { readImages } from "../scripts/board-images.mjs";

const RECORD = `---
id: m5cardputer
type: board
images:
  photo: https://example.com/front.jpg
  pinout: https://example.com/pins.png
sources:
- field: '*'
  url: https://example.com/
---
body`;

test("the build script reads a record's own id and cited picture URLs", () => {
  assert.deepEqual(readImages(RECORD), { id: "m5cardputer", photo: "https://example.com/front.jpg", pinout: "https://example.com/pins.png" });
  assert.deepEqual(readImages(RECORD.replace(/images:\n.*\n.*\n/, "")), { id: "m5cardputer", photo: null, pinout: null });
});

test("the page keeps only http(s) pictures and never invents one", () => {
  assert.deepEqual(parseBoardImages({ a: { photo: "https://x/y.jpg", pinout: null }, b: { photo: "javascript:alert(1)" }, c: null }),
    { a: { photo: "https://x/y.jpg", pinout: null } });
  assert.deepEqual(parseBoardImages(["nope"]), {});
  assert.deepEqual(parseBoardImages(null), {});
});
