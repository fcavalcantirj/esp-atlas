// The flash rail's help around the port picker (plans/2026-12-31-flash-noport): a calm pre-connect checklist, and
// which outcomes open the inline recovery panel (components/verify/ConnectTroubleshooter). Plain module, no React,
// so `node --test` pins it — same split as flash-rail.ts behind FlashAction.
import type { FlashResult } from "./flash-outcome.ts";
import { downloadModeView, type DownloadMode } from "./troubleshooter.ts";

export type FlashHelpTrigger = "no_port" | "not_started";

/** The outcomes that end before anything is written: the picker closed with no port, or the dialog closed unstarted. */
export function flashHelpTrigger(result: FlashResult): FlashHelpTrigger | null {
  return result === "no_port" || result === "not_started" ? result : null;
}

const HEADINGS: Record<FlashHelpTrigger, string> = {
  no_port: "Your board didn't show up in the list",
  not_started: "The flash didn't start — walk through this",
};

export function flashHelpHeading(trigger: FlashHelpTrigger): string {
  return HEADINGS[trigger];
}

/** Three short lines above "Connect and flash": data cable, other serial apps, then the board's plug-in hint —
 * its cited download_mode (and its note, e.g. which of two USB ports) when known, otherwise the generic BOOT line. */
export function preConnectChecklist(downloadMode: DownloadMode | null | undefined, usbConnector: string | null | undefined): string[] {
  const dm = downloadModeView(downloadMode);
  const usb = usbConnector ? ` (${usbConnector.toUpperCase()})` : "";
  const plugIn = `Plug the board in over USB${usb} and pick its port.`;
  return [
    "Use a data USB cable (many are charge-only).",
    "Close Arduino IDE / other serial monitors.",
    dm.isGeneric
      ? `${plugIn} The flasher resets the chip itself; hold BOOT while connecting only if it fails to enter download mode.`
      : [plugIn, dm.steps, dm.note].filter(Boolean).join(" "),
  ];
}
