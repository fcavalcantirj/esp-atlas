import { test } from "node:test";
import assert from "node:assert/strict";
import { donateLinks, parseFunding } from "./donate.ts";

// SPEC-monetization.md §3: the donation links come from .github/FUNDING.yml (GitHub's own file, read at build by
// next.config.ts). A key that is absent, empty or not a plain handle renders no link.

test("the repo's FUNDING.yml shape gives both handles", () => {
  assert.deepEqual(parseFunding("github: fcavalcantirj\nko_fi: fcavalcantirj\n"), { github: "fcavalcantirj", ko_fi: "fcavalcantirj" });
});

test("GitHub's list form and comments are read; other platforms are ignored", () => {
  const text = "# Funding\ngithub: [fcavalcantirj]  # the owner\npatreon: someone\nko_fi: 'abc_1'\ncustom: https://x\n";
  assert.deepEqual(parseFunding(text), { github: "fcavalcantirj", ko_fi: "abc_1" });
});

test("a missing file, an empty key, two handles or a URL in place of a handle give no handle", () => {
  assert.deepEqual(parseFunding(undefined), {});
  assert.deepEqual(parseFunding(""), {});
  assert.deepEqual(parseFunding("github:\nko_fi: ~\n"), {});
  assert.deepEqual(parseFunding("github: [a, b]\n"), {});
  assert.deepEqual(parseFunding("ko_fi: https://ko-fi.com/x\n"), {});
  assert.deepEqual(parseFunding("github: -bad\n"), {});
});

test("links are built only from valid handles, in a fixed order", () => {
  assert.deepEqual(donateLinks({ github: "fcavalcantirj", ko_fi: "fcavalcantirj" }), [
    { target: "github_sponsors", label: "GitHub Sponsors", href: "https://github.com/sponsors/fcavalcantirj" },
    { target: "kofi", label: "Ko-fi", href: "https://ko-fi.com/fcavalcantirj" },
  ]);
  assert.deepEqual(donateLinks({ ko_fi: "x1" }), [{ target: "kofi", label: "Ko-fi", href: "https://ko-fi.com/x1" }]);
  assert.deepEqual(donateLinks({}), []);
  assert.deepEqual(donateLinks({ github: "../evil", ko_fi: "" }), []);
});
