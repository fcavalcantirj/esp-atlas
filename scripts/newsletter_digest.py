#!/usr/bin/env python3
"""Preview of the weekly "new firmware for your board" digest (scripts/newsletter_digest.py, SPEC-monetization.md §7).

The digest SENDS from Vercel (a weekly cron, `apps/web/app/api/cron/newsletter-digest/route.ts`) with the site's one
Resend key; this script only shows, offline, what that run will send. Owner, 2026-12-01: no second Resend key, ever, so
there is no `--send` here.

Deterministic, no LLM: the week's content is every recipe whose first-seen date (docs/telemetry/recipes-seen.json,
written by Jr's tick through jr/recipes_seen.py) falls in [Monday - 7 days, Monday), for the Monday of the given day,
that the site serves (still present, not in data/quarantine.json, status not `build-target`), grouped by board. The
email's bytes match the cron's (scripts/fixtures/newsletter/digest-expected.json is asserted on both sides).

    python3 scripts/newsletter_digest.py                     # this week's plan
    python3 scripts/newsletter_digest.py --week 2026-12-07   # the week of any day
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "apps" / "core" / "src"))

from esp_atlas_core.frontmatter import parse_frontmatter  # noqa: E402

SITE = "https://esp-atlas.com"
TOPIC_PREFIX = "board:"                         # apps/web/lib/newsletter/resend.ts TOPIC_PREFIX
UNSUBSCRIBE = "{{{RESEND_UNSUBSCRIBE_URL}}}"
SEEN = "docs/telemetry/recipes-seen.json"       # jr/recipes_seen.py RELPATH
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class DigestError(Exception):
    """The digest's input cannot be read; nothing is planned."""


def week(day: str) -> tuple[str, str, str]:
    """(monday, since, until) for the week `day` falls in: the Monday (UTC) and the 7 days before it, until exclusive."""
    d = dt.date.fromisoformat(day)
    monday = d - dt.timedelta(days=d.weekday())
    return monday.isoformat(), (monday - dt.timedelta(days=7)).isoformat(), monday.isoformat()


def _seen(repo: Path) -> dict[str, str]:
    try:
        doc = json.loads((repo / SEEN).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise DigestError(f"{SEEN} unreadable: {type(e).__name__}") from e
    recipes = doc.get("recipes") if isinstance(doc, dict) and doc.get("version") == 1 else None
    if not isinstance(recipes, dict) or not all(isinstance(v, str) and _DATE.match(v) for v in recipes.values()):
        raise DigestError(f"{SEEN} malformed")
    return recipes


def _quarantined(repo: Path) -> set[str]:
    try:
        doc = json.loads((repo / "data" / "quarantine.json").read_text(encoding="utf-8"))
        return set((doc.get("recipes") or {}).keys())
    except (OSError, ValueError, AttributeError):
        return set()


def _names(repo: Path, kind: str) -> dict[str, str]:
    pattern = "boards/*/*/board.md" if kind == "board" else "firmware/*/firmware.md"
    out = {}
    for path in sorted((repo / "data").glob(pattern)):
        try:
            fm, _ = parse_frontmatter(path)
        except (OSError, ValueError):
            continue
        if isinstance(fm, dict) and fm.get("id"):
            out[fm["id"]] = str(fm.get("name") or fm["id"])
    return out


def build_digests(repo: Path, since: str, until: str) -> dict:
    """{board_id: {board_name, firmware: [{id, name, status}]}} for served recipes first seen in [since, until)."""
    repo = Path(repo)
    seen = _seen(repo)
    hidden = _quarantined(repo)
    boards, firmware = _names(repo, "board"), _names(repo, "firmware")
    found: dict[str, dict[str, str]] = {}
    for rid, first in sorted(seen.items()):
        if not (since <= first < until) or rid in hidden:
            continue
        path = repo / "data" / "recipes" / rid / "recipe.md"
        try:
            fm, _ = parse_frontmatter(path)
        except (OSError, ValueError):
            continue
        fm = fm if isinstance(fm, dict) else {}
        board, fw, status = fm.get("board"), fm.get("firmware"), fm.get("status")
        if board not in boards or not fw or not status or status == "build-target":
            continue
        found.setdefault(board, {})[fw] = status
    out = {}
    for board in sorted(found):
        items = [{"id": fw, "name": firmware.get(fw, fw), "status": st} for fw, st in found[board].items()]
        out[board] = {"board_name": boards[board], "firmware": sorted(items, key=lambda f: (f["name"].lower(), f["id"]))}
    return out


def compose(board: str, digest: dict) -> dict:
    """Subject, text and HTML for one board. Deterministic: the same digest gives the same bytes."""
    name, fws = digest["board_name"], digest["firmware"]
    shown = ", ".join(f["name"] for f in fws[:3]) + (f" and {len(fws) - 3} more" if len(fws) > 3 else "")
    subject = f"New firmware for {name}: {shown}"
    page = f"{SITE}/parts/{board}"
    lines = [f"New this week on esp-atlas for {name}:", ""]
    lines += [f"- {f['name']} (trust tier: {f['status']}) {SITE}/firmware/{f['id']}" for f in fws]
    lines += ["", f"Every firmware for {name}, with how to flash it: {page}", "",
              "You get this because you confirmed it for this board. One click to stop: " + UNSUBSCRIBE]
    items = "".join(f'<li><a href="{SITE}/firmware/{html.escape(f["id"])}">{html.escape(f["name"])}</a> '
                    f"(trust tier: {html.escape(f['status'])})</li>" for f in fws)
    body = (f"<p>New this week on esp-atlas for <strong>{html.escape(name)}</strong>:</p><ul>{items}</ul>"
            f'<p><a href="{page}">Every firmware for {html.escape(name)}, with how to flash it</a></p>'
            f'<p>You get this because you confirmed it for this board. <a href="{UNSUBSCRIBE}">Unsubscribe</a></p>')
    return {"subject": subject, "text": "\n".join(lines), "html": body}


def main(argv=None) -> int:
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    ap = argparse.ArgumentParser(description="Preview the weekly new-firmware digest (SPEC-monetization.md §7); "
                                             "the Vercel cron sends it")
    ap.add_argument("--repo", type=Path, default=REPO)
    ap.add_argument("--week", default=today, help="any day of the week to preview (UTC date); default today")
    args = ap.parse_args(argv)
    monday, since, until = week(args.week)
    try:
        digests = build_digests(args.repo, since, until)
    except DigestError as e:
        print(f"::error::newsletter digest: {e}")
        return 1
    print(f"newsletter digest, week of {monday} (recipes first seen {since}..{until}, until exclusive): "
          f"{len(digests)} board(s)")
    for board, d in digests.items():
        print(f"  {TOPIC_PREFIX}{board}: {compose(board, d)['subject']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
