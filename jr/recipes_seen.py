"""The first-seen date of every recipe on main: the weekly digest's input (SPEC-monetization.md §7).

`docs/telemetry/recipes-seen.json` is `{"version": 1, "recipes": {recipe_id: "YYYY-MM-DD"}}`. Jr's tick calls
`update(root, today)` every hour: each recipe directory under data/recipes/ that the file lacks gets the tick's UTC date.
Append-only: an entry is never redated or removed (not even when its recipe is deleted), so a recipe is announced in at
most one week. Nothing new writes nothing. The file rides the tick's commit as a docs/telemetry/ bookkeeping path (like
home-order.json); the web build copies it and the Vercel cron reads it.

A missing or unreadable file is never recreated by the tick: a fresh file would date the whole catalog "today" and the
next digest would mail all of it. The first file was seeded from main's first-parent history:

    python3 jr/recipes_seen.py --seed     # the UTC date of the commit that added each recipe.md to main
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RELPATH = "docs/telemetry/recipes-seen.json"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RECIPE = re.compile(r"^data/recipes/([^/]+)/recipe\.md$")
REPO = Path(__file__).resolve().parent.parent


class SeenError(Exception):
    """The seen file (or the history the seed reads) cannot be trusted; nothing is written."""


def recipe_ids(root: Path) -> set[str]:
    return {p.parent.name for p in (Path(root) / "data" / "recipes").glob("*/recipe.md")}


def load(root: Path) -> dict[str, str]:
    """The recipes map; SeenError when the file is missing or malformed."""
    path = Path(root) / RELPATH
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SeenError(f"{RELPATH} unreadable: {type(e).__name__}") from e
    recipes = doc.get("recipes") if isinstance(doc, dict) and doc.get("version") == 1 else None
    if not isinstance(recipes, dict) or not all(isinstance(k, str) and isinstance(v, str) and DATE.match(v)
                                                for k, v in recipes.items()):
        raise SeenError(f"{RELPATH} malformed (want version 1 and recipes {{id: YYYY-MM-DD}})")
    return recipes


def render(recipes: dict[str, str]) -> str:
    return json.dumps({"version": 1, "recipes": dict(sorted(recipes.items()))}, indent=1) + "\n"


def update(root: Path, today: str) -> str | None:
    """Add every recipe the file lacks with `today`; the written path, or None when nothing was new."""
    if not DATE.match(today):
        raise SeenError(f"bad date {today!r}")
    seen = load(root)
    new = sorted(recipe_ids(root) - set(seen))
    if not new:
        return None
    for rid in new:
        seen[rid] = today
    (Path(root) / RELPATH).write_text(render(seen), encoding="utf-8")
    return RELPATH


def seed_from_git(root: Path) -> dict[str, str]:
    """{recipe_id: UTC date of the first-parent commit on HEAD that added its recipe.md}, for the recipes present now."""
    root = Path(root)
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=root, capture_output=True, text=True)
    if shallow.returncode != 0 or shallow.stdout.strip() != "false":
        raise SeenError("the seed needs a full (non-shallow) clone of main")
    p = subprocess.run(["git", "log", "--first-parent", "--diff-filter=A", "--name-only", "--reverse",
                        "--date=format-local:%Y-%m-%d", "--format=%x00%cd", "HEAD", "--", "data/recipes"],
                       cwd=root, capture_output=True, text=True, timeout=300, env={**os.environ, "TZ": "UTC"})
    if p.returncode != 0:
        raise SeenError(f"git log failed: {p.stderr.strip()[:200]}")
    first: dict[str, str] = {}
    date = None
    for line in p.stdout.splitlines():
        if line.startswith("\x00"):
            date = line[1:].strip()
            continue
        m = _RECIPE.match(line.strip())
        if m and date and m.group(1) not in first:
            first[m.group(1)] = date
    present = recipe_ids(root)
    missing = sorted(present - set(first))
    if missing:
        raise SeenError(f"no first-parent addition found for {len(missing)} recipe(s), e.g. {missing[:3]}")
    return {rid: first[rid] for rid in sorted(present)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The recipes' first-seen dates (SPEC-monetization.md §7)")
    ap.add_argument("--root", type=Path, default=REPO)
    ap.add_argument("--seed", action="store_true", help=f"write {RELPATH} from main's first-parent history")
    args = ap.parse_args(argv)
    try:
        if args.seed:
            seed = seed_from_git(args.root)
            (args.root / RELPATH).parent.mkdir(parents=True, exist_ok=True)
            (args.root / RELPATH).write_text(render(seed), encoding="utf-8")
            print(f"recipes-seen: seeded {len(seed)} recipe(s) into {RELPATH}")
        else:
            seen = load(args.root)
            print(f"recipes-seen: {len(seen)} recipe(s); {len(recipe_ids(args.root) - set(seen))} on this tree not in it yet")
    except SeenError as e:
        print(f"::error::recipes-seen: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
