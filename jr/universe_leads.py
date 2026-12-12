"""EspAtlas Jr — board-universe leads (jr/universe_leads.py; SPEC-demand-work-consumer.md "Universe work").

The committed `data/board_universe.json` (scripts/build_board_universe.py) lists the ESP32 boards the toolchains
build for. A pioarduino entry that resolves to no catalog board is a board the catalog lacks: ONE lead for the
daily demand job's universe class, which hands it to the executor as one board work item. A lead is a hint, never
a catalog fact (as SPEC-pam-discovery.md): the executor authors the board from the vendor's primary sources.

A lead is a pioarduino entry (each carries `vendor` and `vendor_url`, the vendor's product page; an arduino-esp32
entry has no product URL and is not a lead in this slice) that
  1. resolves to no catalog board (jr/board_alias.resolve_entry, explicit aliases included);
  2. is not the same board as any universe entry that DOES resolve, by board_alias's own compact rules applied
     entry to entry (an arduino-esp32 twin may resolve through an alias);
  3. has a `soc` the catalog has a record for;
  4. is not a generic core definition (`generic_definition`).
Entries those same compact rules make one board are ONE lead, represented by the smallest universe key. Leads
whose vendor names a catalog brand come first, then by term, then by key.

Pure over its inputs (`build`); `read` loads them from one tree. No network, no writes, no model.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "apps" / "core" / "src"))       # board_alias reads records through esp_atlas_core

import board_alias as ba  # noqa: E402
import research_work as rw  # noqa: E402

REGISTRY_SOURCE = "pioarduino"
REGISTRY_NAME = "pioarduino boards/*.json"
UNIVERSE_RELPATH = Path("data") / "board_universe.json"
ALIASES_RELPATH = Path("jr") / "board_aliases.json"
REGISTRY_FIELDS = ("name", "repo", "ref", "url", "fetched")

# A generic core definition names a chip configuration, not a product (SPEC "Universe work", rule 4): the name,
# without a leading "Espressif", says "generic", or is an ESP32 chip name followed only by "Dev Module"/"Module",
# or only by memory words.
_GENERIC = (re.compile(r"\bgeneric\b", re.I),
            re.compile(r"^esp32[\w-]*\s+(?:dev\s+)?module$", re.I),
            re.compile(r"^esp32[\w-]*[\s(]+(?:\d+\s*mb|qio|qd|opi|psram|flash|[\s,/()])+$", re.I))
_LEADING_VENDOR = re.compile(r"^espressif\s+", re.I)


class UniverseError(ValueError):
    """The universe cannot be read: no lead list, never an empty one."""


def generic_definition(entry: dict) -> bool:
    name = _LEADING_VENDOR.sub("", str((entry or {}).get("name") or "").strip())
    return bool(name) and any(p.search(name) for p in _GENERIC)


def _hint(value, limit: int = 160) -> bool:
    return (isinstance(value, str) and bool(value.strip()) and len(value) <= limit
            and not any(ord(c) < 32 for c in value))


def _url(value) -> bool:
    return (isinstance(value, str) and len(value) <= 2048 and not any(c.isspace() for c in value)
            and value.startswith(("https://", "http://")) and len(value) > len("https://"))


def _lead_entry(e) -> bool:
    """A pioarduino entry a lead can be built from: a key, a name, a vendor, both URLs."""
    return (isinstance(e, dict) and e.get("source") == REGISTRY_SOURCE
            and isinstance(e.get("key"), str) and e["key"] == f"{REGISTRY_SOURCE}:{e.get('id')}"
            and _hint(e.get("name")) and _hint(e.get("vendor")) and _url(e.get("vendor_url"))
            and isinstance(e.get("url"), str) and e["url"].startswith("https://"))


def _registry(universe) -> dict:
    if not isinstance(universe, dict) or not isinstance(universe.get("boards"), list):
        raise UniverseError("universe has no board list")
    generated = universe.get("generated")
    if not (isinstance(generated, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", generated)):
        raise UniverseError(f"unreadable universe date {generated!r}")
    sources = [s for s in universe.get("sources") or [] if isinstance(s, dict) and s.get("name") == REGISTRY_NAME]
    if len(sources) != 1 or not all(_hint(sources[0].get(f), 2048) for f in REGISTRY_FIELDS):
        raise UniverseError(f"universe names no readable {REGISTRY_NAME!r} source")
    if not all(isinstance(e, dict) and isinstance(e.get("key"), str) for e in universe["boards"]):
        raise UniverseError("unreadable universe entry")
    return {f: sources[0][f] for f in REGISTRY_FIELDS}


def _pseudo(entry: dict) -> dict:
    """A universe entry shaped as an atlas board, so board_alias's own rules can compare two entries."""
    return {entry["key"]: {"id": entry.get("id") or "", "name": entry.get("name") or "", "aka": [],
                           "soc": entry.get("soc"), "brand": ba.compact(entry.get("vendor") or "")}}


def same_board(a: dict, b: dict) -> bool:
    """board_alias's compact rules (equality, then vendor-prefix / memory-SKU containment), either direction,
    with the soc agreeing: the two entries name one board."""
    if a.get("soc") is None or a.get("soc") != b.get("soc"):
        return False
    return ba.resolve_entry(a, _pseudo(b), {}) is not None or ba.resolve_entry(b, _pseudo(a), {}) is not None


def brand_for(vendor: str | None, brands: dict) -> str | None:
    """The one catalog brand whose compact id/name (or board_alias's vendor prefixes for it) the vendor names:
    equal, or the vendor's compact name starting with a name of at least 5 characters ("Heltec Automation" →
    heltec). None when no brand or more than one matches."""
    v = ba.compact(vendor)
    if not v:
        return None
    hits = set()
    for slug, names in brands.items():
        keys = {ba.compact(n) for n in names} | {ba.compact(slug)} | ba._BRAND_PREFIXES.get(slug, set())
        if any(v == k or (len(k) >= 5 and v.startswith(k)) for k in keys if k):
            hits.add(slug)
    return next(iter(hits)) if len(hits) == 1 else None


def build(universe: dict, *, boards: dict, aliases: dict, socs, brands: dict) -> dict:
    """{generated, registry, leads} from a parsed universe and the catalog it is read against. Raises UniverseError
    on an unreadable universe; an entry that cannot make a lead is skipped. Inputs are never mutated."""
    registry = _registry(universe)
    entries = sorted(universe["boards"], key=lambda e: e["key"])
    resolved = [e for e in entries if ba.resolve_entry(e, boards, aliases) is not None]
    resolved_keys = {e["key"] for e in resolved}
    pool = [e for e in entries if e["key"] not in resolved_keys and _lead_entry(e)
            and e.get("soc") in socs and not generic_definition(e)]
    parent = {e["key"]: e["key"] for e in pool}

    def root(k):
        while parent[k] != k:
            k = parent[k]
        return k
    for i, a in enumerate(pool):
        for b in pool[i + 1:]:
            if same_board(a, b):
                ra, rb = root(a["key"]), root(b["key"])
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
    groups: dict[str, list[dict]] = {}
    for e in pool:
        groups.setdefault(root(e["key"]), []).append(e)
    leads = []
    for rep_key, members in groups.items():
        if any(same_board(m, r) for m in members for r in resolved):
            continue                                    # catalogued through a twin entry that resolves
        rep = next(m for m in members if m["key"] == rep_key)
        leads.append({"source_key": rep_key, "entries": sorted(m["key"] for m in members),
                      "name_hint": rep["name"].strip(), "chip_hint": rep["soc"], "vendor_hint": rep["vendor"].strip(),
                      "brand": brand_for(rep["vendor"], brands), "page": rep["vendor_url"],
                      "registry_url": rep["url"]})
    leads.sort(key=lambda x: (x["brand"] is None, rw.term_key(x["name_hint"]), x["name_hint"], x["source_key"]))
    return {"generated": universe["generated"], "registry": registry, "leads": leads}


provenance = rw.universe_provenance      # the candidate's `universe` provenance for one lead, on its listing day


def _catalog_brands(root: Path, boards: dict) -> dict:
    """{brand slug: {its names}}: every brand record (id, name) and every board folder's brand."""
    import tools
    out: dict[str, set] = {}
    for md in sorted((root / "data" / "brands").glob("*/brand.md")):
        fm = tools._frontmatter(md)
        slug = fm.get("id") or md.parent.name
        out.setdefault(slug, set()).update(n for n in (slug, fm.get("name")) if isinstance(n, str) and n)
    for b in boards.values():
        if b.get("brand"):
            out.setdefault(b["brand"], set()).add(b["brand"])
    return out


def _catalog_socs(root: Path) -> set:
    """The soc ids the catalog has a record for (data/socs/<id>/chip.md), as esp_atlas_core.validate.known_ids reads
    them, without its scan of every firmware and recipe (5.6 s of a 7.6 s read, measured 2026-12-12)."""
    import tools
    from esp_atlas_core.frontmatter import DATA_PATTERNS
    return {fm["id"] for md in sorted((root / "data").glob(DATA_PATTERNS["soc"]))
            for fm in [tools._frontmatter(md)] if isinstance(fm, dict) and fm.get("id")}


def read(root: Path) -> dict:
    """The lead state of one tree (the demand job's worktree): its universe, its catalog, its aliases."""
    import json
    root = Path(root)
    try:
        universe = json.loads((root / UNIVERSE_RELPATH).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise UniverseError(f"{UNIVERSE_RELPATH} unreadable: {e}") from e
    boards = ba.atlas_boards(root)
    aliases = ba.explicit_aliases(root / ALIASES_RELPATH)
    return build(universe, boards=boards, aliases=aliases, socs=_catalog_socs(root),
                 brands=_catalog_brands(root, boards))
