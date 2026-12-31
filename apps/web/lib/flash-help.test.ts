import { test } from "node:test";
import { readFileSync } from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import { flashHelpHeading, flashHelpTrigger, preConnectChecklist } from "./flash-help.ts";
import { GENERIC_DOWNLOAD_STEPS } from "./troubleshooter.ts";
import type { FlashResult } from "./flash-outcome.ts";

// Half of all flash attempts died at the port picker (Jr, 28 days to 2026-12-31: 5 no_port + 1 not_started
// of 10). The flash rail now warns calmly before connecting and recovers inline after (plans/2026-12-31-flash-noport).

test("only a port-picker dead end or an unstarted flash triggers the recovery panel", () => {
  assert.equal(flashHelpTrigger("no_port"), "no_port");
  assert.equal(flashHelpTrigger("not_started"), "not_started");
  for (const result of ["success", "failed", "aborted", "unknown"] as FlashResult[]) {
    assert.equal(flashHelpTrigger(result), null, result);
  }
});

test("the no_port panel says the board did not show up in the list", () => {
  assert.equal(flashHelpHeading("no_port"), "Your board didn't show up in the list");
  assert.ok(flashHelpHeading("not_started").length > 0);
});

test("the pre-connect checklist is three calm lines: data cable, other serial apps, the plug-in hint", () => {
  const lines = preConnectChecklist(null, "usb-c");
  assert.equal(lines.length, 3);
  assert.equal(lines[0], "Use a data USB cable (many are charge-only).");
  assert.equal(lines[1], "Close Arduino IDE / other serial monitors.");
  assert.match(lines[2], /USB \(USB-C\)/);
  // Absent download_mode: the generic BOOT line, as before.
  assert.match(lines[2], /hold BOOT while connecting only if it fails to enter download mode/);
  for (const line of lines) assert.doesNotMatch(line, /brick|danger|warning|erase|damage/i, line);
});

test("a board's cited download_mode replaces the generic BOOT line", () => {
  const steps = "Hold down Boot, then press Reset, then release Boot to enter Firmware Download mode";
  const lines = preConnectChecklist({ mode: "manual", steps, note: "Use the UART port." }, null);
  assert.equal(lines.length, 3);
  // The board's cited note (e.g. which of two USB ports) is a plug-in instruction: it stays on the line, not behind Why?.
  assert.ok(lines[2].endsWith(`${steps} Use the UART port.`), lines[2]);
  assert.ok(!lines[2].includes(GENERIC_DOWNLOAD_STEPS));
  assert.doesNotMatch(lines[2], /hold BOOT while connecting/);
});

// FlashAction is a React client component node --test cannot render (see flash-rail.test.ts); pin at the source
// that the recovery panel is the shared ConnectTroubleshooter, prefilled with the recipe's board, retrying the same
// connect.
const source = (rel: string) => readFileSync(path.resolve(import.meta.dirname, rel), "utf8");
const flashAction = source("../components/flash/FlashAction.tsx");
const troubleshooter = source("../components/verify/ConnectTroubleshooter.tsx");

test("a no_port outcome on the flash rail renders ConnectTroubleshooter with the recipe's board preselected", () => {
  assert.match(flashAction, /import ConnectTroubleshooter from "@\/components\/verify\/ConnectTroubleshooter";/);
  const ready = flashAction.indexOf('{phase.kind === "ready" && (');
  const handoffAt = flashAction.indexOf('{phase.kind === "handoff" && (');
  const panel = flashAction.indexOf("<ConnectTroubleshooter");
  assert.ok(panel > ready && panel < handoffAt, "the recovery panel sits on the ready rail");
  assert.equal(flashAction.indexOf("<ConnectTroubleshooter", panel + 1), -1, "one recovery panel");
  const tag = flashAction.slice(panel, flashAction.indexOf("/>", panel));
  assert.match(tag, /defaultBoardId=\{recipe\.board\}/);
  assert.match(tag, /heading=\{flashHelpHeading\(help\)\}/);
  assert.match(tag, /onRetry=\{retryConnect\}/);
  // The no_port step and the closed dialog both go through the one trigger rule.
  assert.match(flashAction, /showHelp\("no_port"\)/);
  assert.match(flashAction, /showHelp\(flashHelpTrigger\(outcome\.result\)\)/);
  assert.match(flashAction, /track\("flash_help_shown", \{ recipe_id: recipe\.id, trigger \}\)/);
});

test("Try again fires flash_retry and clicks the same Connect and flash button", () => {
  const at = flashAction.indexOf("function retryConnect()");
  assert.ok(at > 0);
  const body = flashAction.slice(at, flashAction.indexOf("\n  }\n", at));
  assert.match(body, /track\("flash_retry", \{ recipe_id: recipe\.id \}\)/);
  // Consent unchecked: the button is disabled, so a click would do nothing yet count a retry — send them to consent.
  assert.match(body, /if \(!button \|\| button\.disabled\) \{\s+consentInput\.current\?\.focus\(\);\s+return;\s+\}/);
  assert.ok(body.indexOf("button.disabled") < body.indexOf('track("flash_retry"'), "no flash_retry for a click that cannot connect");
  // Focus moves to the button before the panel holding Try again unmounts.
  assert.match(body, /button\.focus\(\);\s+button\.click\(\);/);
  assert.match(flashAction, /ref=\{connectButton\}\s+slot="activate"/);
});

test("the pre-connect checklist renders above the Connect and flash button", () => {
  const checklist = flashAction.indexOf("preConnectChecklist(downloadMode, usbConnector)");
  const button = flashAction.indexOf("<esp-web-install-button manifest=");
  const ready = flashAction.indexOf('{phase.kind === "ready" && (');
  assert.ok(checklist > 0 && ready > 0 && button > 0);
  const list = flashAction.indexOf('className="flash-preconnect"');
  assert.ok(list > ready && list < button, "the checklist sits on the ready rail, above the button");
  assert.match(flashAction, /<summary>Why\?<\/summary>/);
  assert.doesNotMatch(flashAction, /dmView\.note && <p className="muted flash-hint">\{dmView\.note\}<\/p>\}\s+<\/details>/);
});

test("closing the drawer forgets a pending connect, so a later picker cancel is not this recipe's", () => {
  const close = flashAction.indexOf('setPreflight({ kind: "closed" });');
  assert.ok(close > 0);
  assert.match(flashAction.slice(close, close + 200), /connectedAt\.current = null;/);
});

test("ConnectTroubleshooter takes the caller's heading and walks cable, driver, download mode, port busy, dialout", () => {
  assert.match(troubleshooter, /heading = "Couldn’t connect\? Walk through this"/);
  assert.match(troubleshooter, /\{heading\}<\/h4>/);
  const order = ["<strong>data</strong>", "usbDriverHint(selected)", "download / flash mode", "Close any other serial app", "dialout"];
  const at = order.map((m) => troubleshooter.indexOf(m));
  assert.ok(at.every((i) => i > 0), JSON.stringify(at));
  assert.deepEqual([...at].sort((a, b) => a - b), at, "steps in the spec's order");
});

test("the new events are typed and listed in the README", () => {
  const analytics = source("analytics.ts");
  const readme = source("../README.md");
  for (const name of ["flash_help_shown", "flash_retry"]) {
    assert.match(analytics, new RegExp(`\\| "${name}"`), name);
    assert.ok(readme.includes(`\`${name}\``), name);
  }
  assert.match(readme, /`flash_help_shown`.*`recipe_id, trigger \(no_port\\\|not_started\)`/);
});
