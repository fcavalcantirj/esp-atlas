"""Link catalog boards to the PlatformIO board definitions that ARE them (jr/platformio_link.py).

Jr redesign plan, step 3 (2026-11-22). A build-target fact ("at commit S, PlatformIO V resolves env E to the
board option B") reaches a board page only through the board's cited `platformio_definitions`. This resolver
derives those entries from evidence, never from name similarity:

  R1  the board record already cites the definition's manifest file (`.../platform-espressif32/blob/<ref>/
      boards/<id>.json`): the record's authors linked it. Several definitions may link this way (the memory
      variants of one dev-kit, each cited).
  R2  the definition's own manifest `url` (its product page) is one of the board's cited source URLs
      (scheme, `www.` and a trailing slash ignored). R2 alone links at most ONE definition to a board.
  Refused, always: a definition that would link to more than one board; a manifest whose build.mcu disagrees
  with the board's soc; a board with more than one R2-only definition.

Identity is the manifest's bytes. Measured 2026-11-22: a definition's manifest is byte-identical across every
release of its lineage (official v6.9.0 = v6.12.0 = v8.0.0; pioarduino 55.03.37 = 55.03.313 = 61.04.00) and
differs between the two lineages. So each linked lineage gets one entry {id, platform_package, manifest_digest
(sha256 of the manifest file)} and one `platformio_definitions` source citing that manifest at the pinned tag.

2026-12-16: the field is under the backfill gate (jr/gated_fields.json). The trusted `claims` check re-derives an
added `platformio_definitions` with `derive` on MAIN's catalog, so the evidence is main's records, never the PR's.
The manifests come from each lineage's release tarball at its pinned tag (`fetch`): measured 2026-12-16, the
v8.0.0 and 61.04.00 tarballs hold 314 and 305 board manifests, and the sha256 of each file in them equals all 78
manifest_digest values the catalog records, in two requests instead of one per manifest. scripts/
link_platformio_definitions.py is the plan/apply CLI over this module.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import tarfile
import urllib.request
from pathlib import Path

import yaml

from writers import _FENCE, _block_span, _key_line

FIELD = "platformio_definitions"
# lineage -> (GitHub repo, pinned tag, the package spec an env names)
LINEAGES = {
    "official": ("platformio/platform-espressif32", "v8.0.0", "platformio/espressif32@8.0.0"),
    "pioarduino": ("pioarduino/platform-espressif32", "61.04.00",
                   "https://github.com/pioarduino/platform-espressif32/releases/download/61.04.00/platform-espressif32.zip"),
}
_MANIFEST_REF = re.compile(r"github\.com/(platformio|pioarduino)/platform-espressif32/blob/[^/]+/boards/([^/]+)\.json$")
MAX_TARBALL_BYTES = 64 * 1024 * 1024        # the 61.04.00 tarball is 1.9 MB (2026-12-16)


class Unreadable(Exception):
    """A lineage's manifests could not be read whole: never a partial set (it could change what links)."""


def norm(url: str | None) -> str:
    u = (url or "").strip().lower()
    u = re.sub(r"^https?://(www\.)?", "", u)
    return u.rstrip("/")


def _soc(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def plan(boards: dict, manifests: dict) -> tuple[dict, list]:
    """(links {board_id: [definition_id, ...]}, refusals [(board_id, reason)]). Pure.

    `boards`: {id: {"soc": str, "urls": [cited urls]}}; `manifests`: {definition_id: {lineage: {"url", "mcu",
    "digest"}}}."""
    r1, r2 = {}, {}
    by_url: dict[str, set] = {}
    for did, lines in manifests.items():
        for m in lines.values():
            if m.get("url"):
                by_url.setdefault(norm(m["url"]), set()).add(did)
    for bid, b in boards.items():
        cited = [u or "" for u in b.get("urls") or []]
        r1[bid] = {m.group(2) for u in cited if (m := _MANIFEST_REF.search(u)) and m.group(2) in manifests}
        r2[bid] = set().union(*(by_url.get(norm(u), set()) for u in cited)) if cited else set()
    claimed: dict[str, set] = {}
    for bid in boards:
        for did in r1[bid] | r2[bid]:
            claimed.setdefault(did, set()).add(bid)
    links, refusals = {}, []
    for bid, b in sorted(boards.items()):
        r2_only = r2[bid] - r1[bid]
        if len(r2_only) > 1 or (r2_only and r1[bid]):
            refusals.append((bid, f"several definitions by product url only: {sorted(r2_only)}"))
            continue
        ids = []
        for did in sorted(r1[bid] | r2[bid]):
            if len(claimed[did]) > 1:
                refusals.append((bid, f"{did} would link to several boards: {sorted(claimed[did])}"))
                continue
            mcus = {_soc(m.get("mcu")) for m in manifests[did].values()}
            if b.get("soc") and _soc(b["soc"]) not in mcus:
                refusals.append((bid, f"{did} mcu {sorted(mcus)} != board soc {b['soc']}"))
                continue
            ids.append(did)
        if ids:
            links[bid] = ids
    return links, refusals


def entries_for(ids: list[str], manifests: dict) -> tuple[list[dict], list[str]]:
    """(platformio_definitions entries, manifest urls to cite) for the linked definition ids."""
    entries, urls = [], []
    for did in ids:
        for lineage, (repo, tag, package) in LINEAGES.items():
            m = manifests[did].get(lineage)
            if not m:
                continue
            entries.append({"id": did, "platform_package": package, "manifest_digest": m["digest"]})
            urls.append(f"https://github.com/{repo}/blob/{tag}/boards/{did}.json")
    return entries, urls


def write_definitions(board_md: Path, entries: list[dict], urls: list[str], today: str) -> bool:
    """Set `platformio_definitions` and append one `field: platformio_definitions` source per manifest url.
    Verify-before-write: the result is re-parsed; every other key must be byte-identical and the new values
    exact, or ValueError and the file is untouched. Returns True when the file changed."""
    with open(board_md, encoding="utf-8", newline="") as f:
        text = f.read()
    m = _FENCE.match(text)
    if not m:
        raise ValueError(f"{board_md}: no frontmatter fence")
    head, rest = m.group(1), text[m.end():]
    old = yaml.safe_load(head)
    if old.get("platformio_definitions") == entries:
        return False
    if "platformio_definitions" in old:
        raise ValueError(f"{board_md}: already has different platformio_definitions; refusing to overwrite")
    lines = head.split("\n")
    s = _key_line(lines, "sources")
    if s is None or not re.match(r"^\s*(#.*)?$", lines[s][len("sources:"):]):
        raise ValueError(f"{board_md}: sources is not a block list")
    end, ind = _block_span(lines, s)
    new_sources = []
    for u in urls:
        new_sources += [f"{ind}- field: platformio_definitions", f"{ind}  url: {u}", f"{ind}  verified: '{today}'"]
    lines[end:end] = new_sources
    block = ["platformio_definitions:"]
    for e in entries:
        block += [f"- id: {e['id']}", f"  platform_package: {e['platform_package']}", f"  manifest_digest: {e['manifest_digest']}"]
    lines[s:s] = block
    new_head = "\n".join(lines)
    new = yaml.safe_load(new_head)
    expect = dict(old, platformio_definitions=entries)
    expect["sources"] = list(old["sources"]) + [{"field": "platformio_definitions", "url": u, "verified": today} for u in urls]
    if new != expect:
        raise ValueError(f"{board_md}: the edit would change more than platformio_definitions and its sources")
    out = text[:m.start(1)] + new_head + text[m.end(1):]
    with open(board_md, "w", encoding="utf-8", newline="") as f:
        f.write(out)
    return True


# --- the manifests: one release tarball per lineage, at its pinned tag ---------------------------------------------

def tarball_url(lineage: str) -> str:
    repo, tag, _pkg = LINEAGES[lineage]
    return f"https://codeload.github.com/{repo}/tar.gz/refs/tags/{tag}"


def read_tarball(raw: bytes) -> dict:
    """{definition_id: {"url", "mcu", "digest"}} from a release tarball: every `<root>/boards/<id>.json` file, the
    digest the sha256 of its own bytes. Unreadable on a damaged archive, a manifest that is not JSON, or none at all."""
    out = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as t:
            for m in t.getmembers():
                parts = m.name.split("/")
                if not (m.isfile() and len(parts) == 3 and parts[1] == "boards" and parts[2].endswith(".json")):
                    continue
                body = t.extractfile(m).read()
                d = json.loads(body)
                out[parts[2][:-len(".json")]] = {"url": d.get("url"), "mcu": (d.get("build") or {}).get("mcu"),
                                                 "digest": hashlib.sha256(body).hexdigest()}
    except (tarfile.TarError, OSError, EOFError, ValueError, AttributeError, TypeError) as e:
        raise Unreadable(f"unreadable manifest tarball: {e}") from e
    if not out:
        raise Unreadable("the tarball holds no board manifest")
    return out


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "esp-atlas-jr"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read(MAX_TARBALL_BYTES + 1)
    if len(raw) > MAX_TARBALL_BYTES:
        raise Unreadable(f"{url}: larger than {MAX_TARBALL_BYTES} bytes")
    return raw


def fetch(get=None) -> tuple[dict, dict]:
    """(manifests {definition_id: {lineage: {"url", "mcu", "digest"}}}, sources {tarball url: sha256}). Every lineage
    is read whole or Unreadable is raised."""
    get = get or _get
    manifests: dict = {}
    sources: dict = {}
    for lineage in LINEAGES:
        url = tarball_url(lineage)
        try:
            raw = get(url)
        except Unreadable:
            raise
        except Exception as e:  # noqa: BLE001 — any transport failure is an unreadable lineage
            raise Unreadable(f"{url}: {e}") from e
        if not isinstance(raw, (bytes, bytearray)):
            raise Unreadable(f"{url}: no bytes")
        for did, m in read_tarball(bytes(raw)).items():
            manifests.setdefault(did, {})[lineage] = m
        sources[url] = hashlib.sha256(raw).hexdigest()
    return manifests, sources


_CACHE: dict = {}


def fetch_cached(get=None) -> tuple[dict, dict]:
    """`fetch` once per process (a run judges or writes many boards against the same pinned manifests)."""
    if "v" not in _CACHE:
        _CACHE["v"] = fetch(get)
    return _CACHE["v"]


# --- one catalog, one board ------------------------------------------------------------------------------------

def catalog_boards(data_dir: Path) -> dict:
    """{board id: {"soc", "urls", "path"}} for every data/boards/*/*/board.md under `data_dir`."""
    out = {}
    for path in sorted(Path(data_dir).glob("boards/*/*/board.md")):
        m = _FENCE.match(path.read_text(encoding="utf-8"))
        fm = yaml.safe_load(m.group(1)) if m else None
        if isinstance(fm, dict) and isinstance(fm.get("id"), str):
            out[fm["id"]] = {"soc": fm.get("soc"), "path": path,
                             "urls": [s.get("url") for s in fm.get("sources") or [] if isinstance(s, dict)]}
    return out


def derive(board_id: str, data_dir: Path, manifests: dict) -> tuple[list[dict], list[str]] | None:
    """(entries, manifest urls) the linker gives `board_id` on the catalog under `data_dir`, or None (no link)."""
    links, _refusals = plan(catalog_boards(data_dir), manifests)
    ids = links.get(board_id)
    return entries_for(ids, manifests) if ids else None
