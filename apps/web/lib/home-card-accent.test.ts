import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// The first screen's cards carry the site's accent like the "Run a firmware" shelf below them (owner, 2026-11-30:
// "where's the orange details?"): the "Flash guide · N boards" line in --accent and a corner chevron that turns
// accent on hover. AA (4.5:1) at rest on --surface and on the hover tile (--accent-soft), in both themes.
const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");

function rgb(hex: string): number[] {
  return hex.match(/[a-f\d]{2}/gi)!.map((part) => parseInt(part, 16));
}

function luminance(c: number[]): number {
  const [r, g, b] = c.map((v) => {
    const channel = v / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: number[], b: number[]): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

function rule(selector: string): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const m = css.match(new RegExp(`(?:^|\\n)${escaped}\\s*\\{([^}]+)\\}`));
  assert.ok(m, `no rule for ${selector}`);
  return m[1];
}

test("the card's count line is the accent, and stays readable on the hover tile", () => {
  assert.match(rule(".home-card-line"), /color:\s*var\(--accent\)/);
  const hover = rule(".home-card:hover .home-card-line,\n.home-card:focus-visible .home-card-line");
  const mix = hover.match(/color-mix\(in srgb, var\(--accent\) (\d+)%, var\(--fg\)\)/);
  assert.ok(mix, hover);
});

test("the card carries the shelf's corner chevron, accent on hover", () => {
  assert.match(rule(".home-card::after"), /content:\s*"›"/);
  assert.match(rule(".home-card:hover::after,\n.home-card:focus-visible::after"), /color:\s*var\(--accent\)/);
  assert.match(rule(".home-card"), /position:\s*relative/);
});

for (const theme of [":root", '[data-theme="dark"]']) {
  test(`the accent line meets AA at rest and on hover in ${theme}`, () => {
    const tokens = css.slice(css.indexOf(`${theme} {`)).split("}")[0];
    const tok = (name: string) => rgb(tokens.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`))![1]);
    const share = Number(rule(".home-card:hover .home-card-line,\n.home-card:focus-visible .home-card-line")
      .match(/var\(--accent\) (\d+)%/)![1]) / 100;
    const accent = tok("accent");
    const mixed = accent.map((v, i) => Math.round(v * share + tok("fg")[i] * (1 - share)));
    assert.ok(contrast(accent, tok("surface")) >= 4.5, `at rest ${contrast(accent, tok("surface")).toFixed(2)}`);
    assert.ok(contrast(mixed, tok("accent-soft")) >= 4.5, `on hover ${contrast(mixed, tok("accent-soft")).toFixed(2)}`);
  });
}
