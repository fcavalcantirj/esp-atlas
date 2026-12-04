import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";

// The first screen's cards carry the site's accent like the "Run a firmware" shelf below them (owner, 2026-11-30:
// "where's the orange details?"): the "Flash guide · N boards" line in --accent and a corner chevron that turns
// accent on hover. The home revamp (2026-12-03) moved the home's rules into their own sheet, app/home.css, and every
// text pair the home draws is AA (4.5:1) in both themes, recomputed here from the tokens.
const globalsUrl = new URL("../app/globals.css", import.meta.url);
const homeUrl = new URL("../app/home.css", import.meta.url);
const globals = readFileSync(globalsUrl, "utf8");
const home = existsSync(homeUrl) ? readFileSync(homeUrl, "utf8") : "";
const css = `${globals}\n${home}`;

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

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function rule(selector: string): string {
  const m = css.match(new RegExp(`(?:^|\\n)${escape(selector)}\\s*\\{([^}]+)\\}`));
  assert.ok(m, `no rule for ${selector}`);
  return m[1];
}

/** The last top-level declaration of `prop` for exactly `selector` (later rules of equal specificity win). */
function decl(selector: string, prop: string): string {
  const values = [...css.matchAll(new RegExp(`(?:^|\\n)${escape(selector)}\\s*\\{([^}]+)\\}`, "g"))]
    .map((m) => m[1].match(new RegExp(`(?:^|[;{\\s])${prop}:\\s*([^;]+);`))?.[1].trim())
    .filter((v): v is string => Boolean(v));
  assert.ok(values.length > 0, `${selector} declares no ${prop}`);
  return values[values.length - 1];
}

function tokens(theme: string) {
  const block = (name: string) => css.slice(css.indexOf(`${name} {`)).split("}")[0];
  const [own, root] = [block(theme), block(":root")];
  return (name: string) => {
    const m = own.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`)) ?? root.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`));
    assert.ok(m, `no token --${name}`);
    return rgb(m[1]);
  };
}

/** var(--x) or color-mix(in srgb, var(--a) N%, var(--b)), the two forms the home's sheet uses. */
function color(expr: string, tok: (name: string) => number[]): number[] {
  const single = expr.match(/^var\(--([\w-]+)\)$/);
  if (single) return tok(single[1]);
  const mix = expr.match(/^color-mix\(in srgb, var\(--([\w-]+)\) (\d+)%, var\(--([\w-]+)\)\)$/);
  assert.ok(mix, `unsupported colour ${expr}`);
  const share = Number(mix[2]) / 100;
  return tok(mix[1]).map((v, i) => Math.round(v * share + tok(mix[3])[i] * (1 - share)));
}

test("the home's rules live in their own sheet, imported by the layout", () => {
  assert.ok(existsSync(homeUrl), "app/home.css is missing");
  const layout = readFileSync(new URL("../app/layout.tsx", import.meta.url), "utf8");
  assert.match(layout, /import "\.\/home\.css";/);
  assert.doesNotMatch(globals, /^\.home-card\b/m, "a .home-card rule is still in globals.css");
});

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

const CARD = ".home-card";
const CARD_HOVER = ".home-card:hover,\n.home-card:focus-visible";
const CONSOLE = ".flash-console";
const BOARD_TILE = ".board-tile";
// [what, foreground (selector, property), background (selector, property) or a token] — the home after IA-r1 (2026-12-03).
const PAIRS: [string, [string, string], [string, string] | string][] = [
  ["console sentence", [CONSOLE, "color"], [CONSOLE, "background"]],
  ["console titlebar", [".console-titlebar", "color"], [CONSOLE, "background"]],
  ["console board slot (inverted box)", [".console-slot--board select", "color"], [".console-slot--board select", "background-color"]],
  ["console pane title", [".console-pane-title", "color"], [CONSOLE, "background"]],
  ["console pane meta", [".console-pane-meta", "color"], [CONSOLE, "background"]],
  ["console status", [".console-status", "color"], [CONSOLE, "background"]],
  ["console monogram", [".console-mark--monogram", "color"], [".console-mark--monogram", "background"]],
  ["console flash button", [".flash-console .flash-action-summary", "color"], [".flash-console .flash-action-summary", "background"]],
  ["console flash button on hover", [".flash-console .flash-action-summary", "color"], [".flash-console .flash-action-summary:hover,\n.flash-console .flash-action-summary:focus-visible", "background"]],
  ["console live line", [".console-live", "color"], [CONSOLE, "background"]],
  ["section \"All\" link", [".console-section-all", "color"], "bg"],
  ["roll tile name", [CARD, "color"], [CARD, "background"]],
  ["roll tile name on hover", [CARD, "color"], [CARD_HOVER, "background"]],
  ["roll tile count line", [".home-card-line", "color"], [CARD, "background"]],
  ["roll tile count line on hover", [".home-card:hover .home-card-line,\n.home-card:focus-visible .home-card-line", "color"], [CARD_HOVER, "background"]],
  ["roll rail mark", [".rail-mark", "color"], [CARD, "background"]],
  ["roll glance", [".popularity-glance", "color"], [CARD, "background"]],
  ["roll glance on hover", [".popularity-glance", "color"], [CARD_HOVER, "background"]],
  ["roll monogram", [".home-card-mark--monogram", "color"], [".home-card-mark--monogram", "background"]],
  ["board tile name", [BOARD_TILE, "color"], [BOARD_TILE, "background"]],
  ["board tile count", [".board-tile-count", "color"], [BOARD_TILE, "background"]],
  ["more-links row", [".home-more a", "color"], "bg"],
  ["menu panel controls", [".icon-btn", "color"], [".site-menu-panel", "background"]],
];

for (const theme of [":root", '[data-theme="dark"]']) {
  test(`every text pair on the home meets AA in ${theme}`, () => {
    const tok = tokens(theme);
    const failures: string[] = [];
    for (const [what, [fgSel, fgProp], bg] of PAIRS) {
      try {
        const fg = color(decl(fgSel, fgProp), tok);
        const back = typeof bg === "string" ? tok(bg) : color(decl(bg[0], bg[1]), tok);
        const ratio = contrast(fg, back);
        if (ratio < 4.5) failures.push(`${what} ${ratio.toFixed(2)}`);
      } catch (error) {
        failures.push(`${what}: ${(error as Error).message.split("\n")[0]}`);
      }
    }
    assert.deepEqual(failures, []);
  });
}
