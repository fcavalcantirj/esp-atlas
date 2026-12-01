// The newsletter's top call to action (SPEC-monetization.md §4, owner 2026-12-01): one line near the top of the page
// that jumps to the form. Pure helpers so the copy and the event params are unit-tested; strings are owner proposals.

/** The form section's id: the CTA is a real `#newsletter` anchor, so it works without JS. */
export const NEWSLETTER_ANCHOR = "newsletter";

interface Board {
  id: string;
  name: string;
}

/** The CTA's line, or null when there is no board to offer (the newsletter is off). */
export function newsletterCtaText(boards: Board[]): string | null {
  if (boards.length === 0) return null;
  return `Get new firmware for ${boards.length === 1 ? boards[0].name : "your board"} by email`;
}

/** `newsletter_cta_click` params: the board only when the page has exactly one (as `newsletter_shown`). */
export function newsletterCtaParams(boards: Board[], surface: "board" | "firmware"): { part_id?: string; surface: "board" | "firmware" } {
  return { part_id: boards.length === 1 ? boards[0].id : undefined, surface };
}
