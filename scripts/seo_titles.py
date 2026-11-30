#!/usr/bin/env python3
"""SERP titles from search demand (scripts/seo_titles.py; site-360 leftovers S1, owner-delegated 2026-11-29).

A firmware page that ranks on Google's first page but is rarely clicked (>= MIN_IMPRESSIONS impressions, position
<= MAX_POSITION, CTR < MAX_CTR in a saved Search Console pull) gets an `seo_title` that leads with the phrase people
search, so the result reads as the thing they asked for. Deterministic and re-runnable (monthly, from a fresh pull);
no hand-picked list.

True to the record, never a new claim: the phrase is taken only when it occurs CONTIGUOUSLY in the record's own
`name` or `summary` (case- and punctuation-insensitive), in the record's own casing. Words merely present apart are
refused: "evil cardputer" is another project's name, not what "Evil Portal for Cardputer" says it is. A query below
MIN_QUERY_IMPRESSIONS is noise and is refused. The title is "<phrase> — <name>" when that fits TITLE_MAX, else
"<phrase> — flash guide"; it always contains the phrase and is at most TITLE_MAX characters.

    python3 scripts/seo_titles.py --pull <gsc pull.json>            # dry run: one line per candidate, with reasons
    python3 scripts/seo_titles.py --pull <gsc pull.json> --write    # writes seo_title on the CHANGE lines only

The pull holds `gsc_page` and `gsc_page_query` rows (`keys`, `impressions`, `ctr`, `position`), as the operator's
GSC pull saves them. Merged from a `seo/titles-*` branch, the change is its own cohort in jr/outcomes.py (+28 days).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FIRMWARE_DIR = REPO / "data" / "firmware"
PAGE_PREFIX = "https://esp-atlas.com/firmware/"
MIN_IMPRESSIONS, MAX_POSITION, MAX_CTR = 100, 10.0, 0.02
MIN_QUERY_IMPRESSIONS = 20
TITLE_MAX = 60                      # apps/web/lib/format.ts TITLE_MAX
DASH = "—"


@dataclass(frozen=True)
class Planned:
    id: str
    action: str                     # change | keep | refuse
    title: str | None
    query: str | None
    impressions: int
    reason: str
    old: str | None = None


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def phrase_in(text: str, query: str) -> str | None:
    """The span of `text` where the query's words occur contiguously (in text's own casing), or None."""
    words = _words(query)
    if not words:
        return None
    pattern = r"(?<![A-Za-z0-9])" + r"[\W_]+".join(re.escape(w) for w in words) + r"(?![A-Za-z0-9])"
    m = re.search(pattern, text or "", re.IGNORECASE)
    return m.group(0) if m else None


def valid_title(title: str, query: str) -> bool:
    return len(title) <= TITLE_MAX and phrase_in(title, query) is not None


def _candidates(pull: dict) -> list[dict]:
    out = []
    for row in pull.get("gsc_page") or []:
        url = (row.get("keys") or [""])[0]
        if not url.startswith(PAGE_PREFIX):
            continue
        if row.get("impressions", 0) >= MIN_IMPRESSIONS and row.get("position", 99) <= MAX_POSITION \
                and row.get("ctr", 1) < MAX_CTR:
            out.append({"id": url[len(PAGE_PREFIX):].strip("/"), "impressions": int(row["impressions"])})
    return sorted(out, key=lambda c: (-c["impressions"], c["id"]))


def _queries(pull: dict, fid: str) -> list[tuple[str, int]]:
    url = PAGE_PREFIX + fid
    rows = [r for r in pull.get("gsc_page_query") or [] if (r.get("keys") or [""])[0] in (url, url + "/")]
    return sorted(((r["keys"][1], int(r.get("impressions", 0))) for r in rows if len(r.get("keys") or []) > 1),
                  key=lambda q: (-q[1], q[0]))


def plan(pull: dict, records: dict) -> list[Planned]:
    """One decision per candidate page, in impression order. Pure: the same pull and records give the same plan."""
    out = []
    for c in _candidates(pull):
        fid, rec = c["id"], records.get(c["id"])
        if rec is None:
            out.append(Planned(fid, "refuse", None, None, c["impressions"], "no firmware record"))
            continue
        name, summary, old = rec.get("name") or fid, rec.get("summary") or "", rec.get("seo_title") or None
        current = old or name
        reasons = []
        for query, imp in _queries(pull, fid):
            shown = phrase_in(name, query) or phrase_in(summary, query)
            fails = ([f"{imp} impressions, below {MIN_QUERY_IMPRESSIONS}"] if imp < MIN_QUERY_IMPRESSIONS else []) + \
                    ([] if shown or phrase_in(current, query) else ["not a phrase in the record's name or summary"])
            if fails:
                reasons.append(f"'{query}': " + ", ".join(fails))
                continue
            if phrase_in(current, query):
                out.append(Planned(fid, "keep", None, query, imp, f"the title already contains '{query}'", old))
                break
            for title in (f"{shown} {DASH} {name}", f"{shown} {DASH} flash guide"):
                if valid_title(title, query):
                    out.append(Planned(fid, "change", title, query, imp, "", old))
                    break
            else:
                reasons.append(f"'{query}' cannot fit a {TITLE_MAX}-character title")
                continue
            break
        else:
            out.append(Planned(fid, "refuse", None, None, c["impressions"],
                               "; ".join(reasons) or "no query rows for this page", old))
    return out


def render_diff(planned: list[Planned]) -> str:
    lines = []
    for p in planned:
        if p.action == "change":
            lines.append(f"CHANGE {p.id}: '{p.old or '(formula)'}' -> '{p.title}' (query '{p.query}', "
                         f"{p.impressions} impressions)")
        else:
            lines.append(f"{p.action.upper()} {p.id}: {p.reason}")
    return "\n".join(lines)


def _frontmatter(text: str) -> str:
    return text.split("\n---", 1)[0] if text.startswith("---") else ""


def load_records(firmware_dir: Path = FIRMWARE_DIR) -> dict:
    """id -> {name, summary, seo_title} from every data/firmware/<id>/firmware.md."""
    import yaml
    out = {}
    for md in sorted(Path(firmware_dir).glob("*/firmware.md")):
        fm = yaml.safe_load(_frontmatter(md.read_text(encoding="utf-8")).lstrip("-\n")) or {}
        out[str(fm.get("id") or md.parent.name)] = {k: fm.get(k) for k in ("name", "summary", "seo_title")}
    return out


def write_title(md: Path, title: str) -> None:
    """Set `seo_title` in a record's frontmatter: replace the line, or insert it after `name:`. Nothing else moves."""
    text = md.read_text(encoding="utf-8")
    line = f"seo_title: {json.dumps(title)}"
    fm_end = text.index("\n---", 3)
    head, rest = text[:fm_end], text[fm_end:]
    if re.search(r"^seo_title:.*$", head, re.M):
        head = re.sub(r"^seo_title:.*$", line.replace("\\", "\\\\"), head, count=1, flags=re.M)
    else:
        head = re.sub(r"^(name:.*)$", lambda m: m.group(1) + "\n" + line, head, count=1, flags=re.M)
    md.write_text(head + rest, encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pull", type=Path, required=True, help="a saved GSC pull (gsc_page, gsc_page_query)")
    ap.add_argument("--write", action="store_true", help="write the CHANGE lines' seo_title (default: dry run)")
    args = ap.parse_args(argv)
    planned = plan(json.loads(args.pull.read_text(encoding="utf-8")), load_records())
    print(render_diff(planned))
    if args.write:
        for p in planned:
            if p.action == "change":
                write_title(FIRMWARE_DIR / p.id / "firmware.md", p.title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
