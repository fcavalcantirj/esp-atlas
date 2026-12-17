#!/usr/bin/env python3
"""Plan or apply the board -> PlatformIO definition links (scripts/link_platformio_definitions.py).

The CLI over jr/platformio_link.py, which holds the rules (R1/R2 evidence, the refusals) and the writer; the trusted
`claims` check re-derives every machine-added `platformio_definitions` with the same module (2026-12-16).

    python3 scripts/link_platformio_definitions.py            # plan only: what would link, what is refused
    python3 scripts/link_platformio_definitions.py --apply    # write the entries (verify-before-write)
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "apps" / "core" / "src"))
sys.path.insert(0, str(REPO / "jr"))

import platformio_link as pl  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--today", default=dt.date.today().isoformat())
    ap.add_argument("--data-dir", default=str(REPO / "data"))
    args = ap.parse_args(argv)
    manifests, _sources = pl.fetch()
    boards = pl.catalog_boards(Path(args.data_dir))
    links, refusals = pl.plan(boards, manifests)
    print(f"{len(manifests)} definitions read ({', '.join(f'{k} {v[1]}' for k, v in pl.LINEAGES.items())}); "
          f"{len(boards)} boards; {len(links)} linked; {len(refusals)} refused")
    changed = 0
    for bid, ids in sorted(links.items()):
        entries, urls = pl.entries_for(ids, manifests)
        print(f"  link {bid}: {', '.join(ids)} ({len(entries)} entries)")
        if args.apply and pl.write_definitions(boards[bid]["path"], entries, urls, args.today):
            changed += 1
    for bid, why in refusals:
        print(f"  refuse {bid}: {why}")
    if args.apply:
        print(f"{changed} board record(s) written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
