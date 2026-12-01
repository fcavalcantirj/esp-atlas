#!/usr/bin/env python3
"""Weekly "new firmware for your board" digest (scripts/newsletter_digest.py, SPEC-monetization.md §4).

Deterministic, no LLM: the content is the catalog diff. For the window [since, until) it lists every recipe ADDED on
the first-parent history of the repo (data/recipes/<board>__<firmware>/recipe.md) that the site still serves (not
`build-target`, not in data/quarantine.json, still present), grouped by board. Each board with something new and a
Resend topic `board:<id>` (someone subscribed) gets one Broadcast scoped to that topic; Resend adds the one-click
unsubscribe headers. Boards nobody subscribed to are skipped. Any provider error stops the run (exit 1).

    python3 scripts/newsletter_digest.py                       # dry run: the last 7 days, prints what it would send
    RESEND_API_KEY=... NEWSLETTER_FROM='esp-atlas <news@esp-atlas.com>' python3 scripts/newsletter_digest.py --send

The owner runs it (or decides that Jr's tick does), with its own Full-access key; it never sends under CI (CI=true).
Resend Free allows 1,000 contacts; from the 1,001st every Broadcast stops until Marketing Pro (DEPLOY.md "Newsletter").
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "apps" / "core" / "src"))

from esp_atlas_core.frontmatter import parse_frontmatter  # noqa: E402

SITE = "https://esp-atlas.com"
SEGMENT_NAME = "esp-atlas newsletter"          # apps/web/lib/newsletter/resend.ts SEGMENT_NAME
TOPIC_PREFIX = "board:"                         # apps/web/lib/newsletter/resend.ts TOPIC_PREFIX
UNSUBSCRIBE = "{{{RESEND_UNSUBSCRIBE_URL}}}"
_RECIPE = re.compile(r"^data/recipes/([a-z0-9][a-z0-9-]*)__([a-z0-9][a-z0-9._-]*)/recipe\.md$")
API = "https://api.resend.com"


def _git(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()[:200]}")
    return p.stdout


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
    """{board_id: {board_name, firmware: [{id, name, status}]}} for recipes added in [since, until)."""
    repo = Path(repo)
    log = _git(repo, "log", "--first-parent", "--diff-filter=A", "--name-only", "--format=",
               f"--since={since}T00:00:00Z", f"--until={until}T00:00:00Z", "HEAD", "--", "data/recipes")
    hidden = _quarantined(repo)
    boards, firmware = _names(repo, "board"), _names(repo, "firmware")
    found: dict[str, dict[str, str]] = {}
    for line in sorted(set(log.splitlines())):
        m = _RECIPE.match(line.strip())
        if not m:
            continue
        board, fw = m.groups()
        path = repo / line.strip()
        if not path.exists() or f"{board}__{fw}" in hidden or board not in boards:
            continue
        try:
            fm, _ = parse_frontmatter(path)
        except (OSError, ValueError):
            continue
        status = (fm or {}).get("status")
        if not status or status == "build-target":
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


def resend_http(api_key: str):
    def call(method: str, path: str, body=None):
        req = urllib.request.Request(f"{API}{path}", method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                                              "User-Agent": "esp-atlas-newsletter-digest/1"})
        time.sleep(0.15)                                  # Resend allows 10 requests/s per team
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return 0, None
    return call


def _list_all(http, path: str) -> list | None:
    out, after = [], ""
    for _ in range(50):
        status, data = http("GET", f"{path}?limit=100" + (f"&after={after}" if after else ""))
        if not (200 <= status < 300) or not isinstance(data, dict) or not isinstance(data.get("data"), list):
            return None
        out += data["data"]
        if not data.get("has_more") or not data["data"]:
            return out
        after = data["data"][-1]["id"]
    return None


def run(repo: Path, since: str, until: str, send: bool, http=None, sender: str = "", reply_to: str = "") -> int:
    digests = build_digests(repo, since, until)
    print(f"newsletter digest {since}..{until}: {len(digests)} board(s) with new firmware")
    if not send:
        for board, d in digests.items():
            print(f"  would send to topic {TOPIC_PREFIX}{board}: {compose(board, d)['subject']}")
        return 0
    segments, topics = _list_all(http, "/segments"), _list_all(http, "/topics")
    if segments is None or topics is None:
        print("::error::newsletter digest: cannot list Resend segments/topics")
        return 1
    seg = next((s["id"] for s in segments if s.get("name") == SEGMENT_NAME), None)
    topic_ids = {t.get("name"): t.get("id") for t in topics}
    if not seg:
        print("  no newsletter segment yet (nobody confirmed): nothing to send")
        return 0
    for board, d in digests.items():
        topic = topic_ids.get(f"{TOPIC_PREFIX}{board}")
        if not topic:
            print(f"  {board}: nobody subscribed, skipped")
            continue
        mail = compose(board, d)
        status, data = http("POST", "/broadcasts", {"segment_id": seg, "topic_id": topic, "from": sender,
                                                     "subject": mail["subject"], "text": mail["text"], "html": mail["html"],
                                                     "name": f"digest {until} {board}", "send": True,
                                                     **({"reply_to": reply_to} if reply_to else {})})
        if not (200 <= status < 300):
            print(f"::error::newsletter digest: Resend refused the broadcast for {board} (HTTP {status}); stopped")
            return 1
        print(f"  {board}: sent ({(data or {}).get('id', '?')})")
    return 0


def main(argv=None) -> int:
    today = dt.datetime.now(dt.timezone.utc).date()
    ap = argparse.ArgumentParser(description="Weekly new-firmware digest per board (SPEC-monetization.md §4)")
    ap.add_argument("--repo", type=Path, default=REPO)
    ap.add_argument("--since", default=(today - dt.timedelta(days=7)).isoformat())
    ap.add_argument("--until", default=today.isoformat(), help="exclusive (UTC date)")
    ap.add_argument("--send", action="store_true", help="send through Resend (needs RESEND_API_KEY and NEWSLETTER_FROM)")
    args = ap.parse_args(argv)
    if not args.send:
        return run(args.repo, args.since, args.until, send=False)
    if os.environ.get("CI", "").strip().lower() == "true":
        print("::error::newsletter digest: refusing --send under CI (CI=true); the owner's runner sends, never CI")
        return 2
    key, sender = os.environ.get("RESEND_API_KEY", "").strip(), os.environ.get("NEWSLETTER_FROM", "").strip()
    if not key or "@" not in sender:
        print("::error::newsletter digest: --send needs RESEND_API_KEY and NEWSLETTER_FROM in the environment")
        return 2
    reply_to = os.environ.get("NEWSLETTER_REPLY_TO", "").strip()
    return run(args.repo, args.since, args.until, send=True, http=resend_http(key), sender=sender,
               reply_to=reply_to if "@" in reply_to else "")


if __name__ == "__main__":
    sys.exit(main())
