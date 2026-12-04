"""A firmware's mark for its home card, resolved from the project's own sources (site-360 leftovers S2a, 2026-11-29).

Deterministic resolver: the values come from here, never from a model. The order of preference (owner, REVIEW-S2-r1,
plus two refinements measured on the 12 most-demanded firmware the same day):

1. **file** — a `logo*`/`icon*` .svg/.png/.webp in the repository root, `assets/`, `media/`, `docs/` or `images/`.
   Deeper `icon*` files were app icons (Flipper ports) and a maintainer's brand (Marauder's `pictures/jcmk_icon_*`).
2. **site** — the project's own website, only on a host listed in `schema/logo-hosts.json` (hosts join by reviewed
   PR): the first `<img>` whose alt says "logo" AND names the project, served from an allowlisted host. Marauder's
   homepage is the maintainer's shop, whose first alt-"logo" image is a merch "Logo Patch".
3. **readme-image** — an image in the README's title block (before the H1, or between it and the next heading),
   from this repository at the pinned commit (never a badge host), that the project calls a logo or banner: in
   its file name, or in an alt of at most five words. Bruce's banner; CatHack's logo right under its H1.
4. **emoji** — the Unicode emoji, or GitHub shortcode (`:shark:`, read through GitHub's own /emojis list), that
   opens the README's H1.
5. nothing — the card draws a monogram of the name; no claim.

Repository images are pinned: `raw.githubusercontent.com/<repo>/<sha>/<path>`. A site image is not immutable, so the
record stores its sha256 and fetch date, and `verify` re-fetches and compares. The record's `logo` carries a
`sources[]` row (`field: logo`): the file or README at that commit, or the site page.

    python3 jr/firmware_logo.py                 # dry run: one line per firmware
    python3 jr/firmware_logo.py --write         # write the records whose mark changed
    python3 jr/firmware_logo.py verify          # re-fetch every site logo; exit 1 on a changed or missing image
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

import yaml

import writers

ROOT = Path(__file__).resolve().parent.parent
HOSTS_PATH = ROOT / "schema" / "logo-hosts.json"
UA = "esp-atlas-logo-resolver (+https://esp-atlas.com)"
TOP_DIRS = ("", "assets/", "media/", "docs/", "images/")
FILE_RE = re.compile(r"^(logo|icon)[^/]*\.(svg|png|webp)$", re.I)
IMAGE_EXT = re.compile(r"\.(svg|png|webp|jpe?g|gif)$", re.I)
BADGE = re.compile(r"shields\.io|badge|gitter|travis-ci|/workflows/|discord|buymeacoffee|ko-fi|paypal", re.I)
HEADING = re.compile(r"^(#{1,6}\s|<h[1-6][\s>])", re.I | re.M)
MD_IMG = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
HTML_IMG = re.compile(r"<img\b([^>]*)>", re.I)
ATTR = re.compile(r"""(\w+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
# The project calls it a logo or banner: in the file name, or in a short alt (a long alt describes a picture:
# "NomadNet browser rendering a node page with block-glyph banners"). An id in a file name named photos and
# screenshots on 2026-11-30 (aciddrop2.png, m5stamp_c3dev_01.jpg, bgNerdMinerV2.png, seeed-xiao-esp32c5.jpg).
MARK_WORD = re.compile(r"(?:^|[^a-z])(logo|banner)", re.I)


def _says_mark(text: str) -> bool:
    """"logo"/"banner" starting a word, camelCase split first (NightDriverLogo-small, SDLogo)."""
    return bool(MARK_WORD.search(re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text or "")))
SHORTCODE = re.compile(r"^:([a-z0-9_+-]+):")
UNICODE_PNG = re.compile(r"/unicode/([0-9a-f]+(?:-[0-9a-f]+)*)\.png")
EMOJI_START = re.compile(r"^([\U0001F000-\U0001FAFF☀-➿⬀-⯿][️‍\U0001F000-\U0001FAFF☀-➿]*)")


def load_hosts(path: Path = HOSTS_PATH) -> frozenset:
    return frozenset(json.loads(path.read_text(encoding="utf-8"))["hosts"])


def raw_url(repo: str, sha: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{sha}/{path}"


# --- rule 1 -------------------------------------------------------------------------------------------------------

def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def repo_file(tree: list[str], fid: str) -> str | None:
    """The logo file in a top folder: `logo*` before `icon*`, the root before deeper folders, then by name. An `icon*`
    file counts only as plain `icon`, `icon-<size>`, or one naming the project (a UI icon like
    `icon_battery-charging.png` is not the project's mark; measured 2026-11-29)."""
    hits = []
    for path in tree:
        folder, _, name = path.rpartition("/")
        folder = folder + "/" if folder else ""
        m = FILE_RE.match(name)
        if m and m.group(1).lower() == "icon":
            rest = PurePosixPath(name).stem[4:].lstrip("-_")
            if rest and not rest.isdigit() and _squash(fid) not in _squash(rest):
                continue
        if m and folder in TOP_DIRS:
            hits.append((m.group(1).lower() != "logo", TOP_DIRS.index(folder), path))
    return min(hits)[2] if hits else None


# --- rule 2 -------------------------------------------------------------------------------------------------------

class _Imgs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.imgs: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.imgs.append({k: v or "" for k, v in attrs})


def _names(fid: str, name: str) -> list[str]:
    keys = {fid.lower(), fid.lower().replace("-", " "), (name or "").lower().strip()}
    first = (name or "").split()
    if first and len(first[0]) >= 4:
        keys.add(first[0].lower())
    return [k for k in keys if k]


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def site_logo(html: str, page: str, fid: str, name: str, hosts: frozenset) -> str | None:
    """The first <img> on an allowlisted page whose alt says "logo" and names the project, itself on an allowlisted host."""
    if _host(page) not in hosts:
        return None
    parser = _Imgs()
    parser.feed(html or "")
    for img in parser.imgs:
        alt, src = img.get("alt", "").lower(), img.get("src", "")
        if not src or "logo" not in alt or not any(k in alt for k in _names(fid, name)):
            continue
        url = urljoin(page, src)
        if urlsplit(url).scheme == "https" and _host(url) in hosts:
            return url
    return None


# --- rule 3 -------------------------------------------------------------------------------------------------------

def _title_block(readme: str) -> str:
    """Text before the H1, plus the H1's section up to the next heading (or before the first heading if no H1)."""
    heads = list(HEADING.finditer(readme))
    if not heads:
        return readme
    h1 = next((h for h in heads if h.group(0).startswith("# ") or h.group(0).lower().startswith("<h1")), None)
    if h1 is None:
        return readme[:heads[0].start()]
    after = [h for h in heads if h.start() > h1.start()]
    return readme[:after[0].start()] if after else readme


def _images(block: str) -> list[tuple[int, str, str]]:
    found = [(m.start(), m.group(2), m.group(1)) for m in MD_IMG.finditer(block)]
    for m in HTML_IMG.finditer(block):
        attrs = {k.lower(): a if a is not None else b for k, a, b in ATTR.findall(m.group(1))}
        if attrs.get("src"):
            found.append((m.start(), attrs["src"], attrs.get("alt", "")))
    return sorted(found)


def _repo_path(src: str, readme_path: str, repo: str) -> str | None:
    """A README image reference -> a path in this repository, or None (another host, another repo)."""
    parts = urlsplit(src)
    if parts.scheme in ("http", "https"):
        host, segs = (parts.hostname or "").lower(), [s for s in parts.path.split("/") if s]
        owner_repo = [s.lower() for s in repo.split("/")]
        if host == "github.com" and len(segs) > 4 and [s.lower() for s in segs[:2]] == owner_repo \
                and segs[2] in ("blob", "raw"):
            return unquote("/".join(segs[4:]))
        if host == "raw.githubusercontent.com" and len(segs) > 3 and [s.lower() for s in segs[:2]] == owner_repo:
            return unquote("/".join(segs[3:]))
        return None
    if parts.scheme or src.startswith("//"):
        return None
    rel = unquote(parts.path)
    base = PurePosixPath() if rel.startswith("/") else PurePosixPath(readme_path).parent   # "/x" = repo root
    joined: list[str] = []
    for seg in (base / rel.lstrip("/")).parts:
        if seg == "..":
            if not joined:
                return None
            joined.pop()
        elif seg not in (".", ""):
            joined.append(seg)
    return "/".join(joined) or None


def readme_image(readme: str, readme_path: str, tree: list[str], fid: str, name: str, repo: str, sha: str) -> str | None:
    """Rule 3: the title block's first image named banner/logo/<id>, in this repository at this commit."""
    tree_set = set(tree)
    for _, src, alt in _images(_title_block(readme or "")):
        if BADGE.search(src):
            continue
        path = _repo_path(src, readme_path, repo)
        if not path or path not in tree_set or not IMAGE_EXT.search(path) or path.lower().endswith(".gif"):
            continue
        if _says_mark(PurePosixPath(path).stem) or (len(alt.split()) <= 5 and _says_mark(alt)):
            return path
    return None


# --- rule 4 -------------------------------------------------------------------------------------------------------

def h1_emoji(readme: str, emojis: dict) -> str | None:
    """The Unicode emoji or GitHub shortcode opening the README's H1; a shortcode maps through GitHub's /emojis list,
    whose image is named by its code points (a custom GitHub image like :octocat: is not an emoji)."""
    h1 = next((line for line in (readme or "").splitlines() if line.startswith("# ")), None)
    if not h1:
        return None
    head = h1[2:].lstrip()
    m = SHORTCODE.match(head)
    if m:
        cp = UNICODE_PNG.search((emojis or {}).get(m.group(1), ""))
        return "".join(chr(int(c, 16)) for c in cp.group(1).split("-")) if cp else None
    m = EMOJI_START.match(head)
    return m.group(1) if m else None


# --- the resolver -------------------------------------------------------------------------------------------------

def resolve(*, repo: str, sha: str, fid: str, name: str, tree: list[str], readme_path: str | None, readme: str,
            emojis: dict, site: dict | None, hosts: frozenset) -> dict | None:
    path = repo_file(tree, fid)
    if path:
        return {"kind": "file", "sha": sha, "path": path, "url": raw_url(repo, sha, path)}
    if site:
        url = site_logo(site.get("html", ""), site["page"], fid, name, hosts)
        if url:
            return {"kind": "site", "url": url, "page": site["page"]}
    if readme_path:
        path = readme_image(readme, readme_path, tree, fid, name, repo, sha)
        if path:
            return {"kind": "readme-image", "sha": sha, "path": path, "url": raw_url(repo, sha, path)}
        emoji = h1_emoji(readme, emojis)
        if emoji:
            return {"kind": "emoji", "emoji": emoji, "sha": sha, "path": readme_path}
    return None


# --- the record ---------------------------------------------------------------------------------------------------

def _split(md: str) -> tuple[dict, str]:
    if not md.startswith("---"):
        return {}, md
    _, front, body = md.split("---", 2)
    return (yaml.safe_load(front) or {}), body


def stored(mark: dict, today: str, sha256: str | None = None) -> dict:
    if mark["kind"] == "site":
        return {"kind": "site", "url": mark["url"], "sha256": sha256, "fetched": today}
    if mark["kind"] == "emoji":
        return {"kind": "emoji", "emoji": mark["emoji"], "sha": mark["sha"]}
    return {"kind": mark["kind"], "url": mark["url"], "sha": mark["sha"]}


def source_url(mark: dict, repo: str, readme_path: str | None) -> str:
    if mark["kind"] == "site":
        return mark["page"]
    path = mark["path"] if mark["kind"] == "file" else (readme_path or mark.get("path"))
    return f"https://github.com/{repo}/blob/{mark['sha']}/{path}"


def _scalar(value) -> str:
    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else str(value)


def apply(md: str, mark: dict | None, repo: str, readme_path: str | None, today: str, sha256: str | None = None) -> str:
    """The record with `logo` and its one `field: logo` source row set to `mark`, or both removed when None.
    A surgical text edit (no YAML re-dump, so no other line of the record moves). Unchanged text when the stored
    logo already equals the new one (the verified date only moves on a change)."""
    fm, _ = _split(md)
    new = stored(mark, today, sha256) if mark else None
    old = fm.get("logo")
    if old is None and new is None:
        return md
    if old is not None and new is not None and \
            {k: v for k, v in old.items() if k != "fetched"} == {k: v for k, v in new.items() if k != "fetched"}:
        return md
    head, front, body = md.split("---", 2)
    lines = front.split("\n")
    i = writers._key_line(lines, "logo")                      # drop the old block: the key and its indented lines
    if i is not None:
        j = i + 1
        while j < len(lines) and lines[j].startswith((" ", "\t")):
            j += 1
        del lines[i:j]
    s = writers._key_line(lines, "sources")
    if s is None:
        raise ValueError("record has no sources: block")
    end, ind = writers._block_span(lines, s)
    items, k = [], s + 1                                       # drop old `field: logo` rows
    while k < end:
        n = k + 1
        while n < end and not lines[n].startswith(ind + "- "):
            n += 1
        block = lines[k:n]
        if not (block and block[0].strip() in ("- field: logo", "- field: 'logo'", '- field: "logo"')):
            items.extend(block)
        k = n
    if new is not None:
        items += [f"{ind}- field: logo", f"{ind}  url: {_scalar(source_url(mark, repo, readme_path))}",
                  f"{ind}  verified: '{today}'"]
    lines[s + 1:end] = items
    if new is not None:
        lines[s:s] = ["logo:"] + [f"  {key}: {_scalar(value) if key != 'fetched' else repr(value)}"
                                  for key, value in new.items()]
    return f"{head}---" + "\n".join(lines) + f"---{body}"


# --- fetching (thin; the rules above are pure) --------------------------------------------------------------------

class FetchError(RuntimeError):
    """A source could not be read. Never "no mark": the record is skipped and keeps its cited logo (review BLOCK of
    #2282, 2026-11-30: a failed tree or README call used to resolve to a monogram, and --write deleted the logo)."""


def _gh(path: str, missing_ok: bool = False):
    """The API answer; None only for a genuine 404 when `missing_ok` (a repository without a README). Anything else
    that isn't an answer (5xx, rate limit, network, an empty body) raises FetchError."""
    p = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    if p.returncode == 0 and p.stdout.strip():
        return json.loads(p.stdout)
    if missing_ok and "HTTP 404" in (p.stderr or ""):
        return None
    raise FetchError(f"gh api {path}: {(p.stderr or 'empty answer').strip()[:160]}")


def _get(url: str, limit: int = 2_000_000) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(limit)


def github_repo(url: str) -> str | None:
    m = re.match(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$", url or "")
    return m.group(1) if m else None


def resolve_record(fm: dict, emojis: dict, hosts: frozenset) -> tuple[dict | None, str, str | None, str | None]:
    """(mark, repo, readme_path, sha256-of-a-site-image) for one record, from live GitHub and the allowlisted site."""
    repo = github_repo(fm.get("url", ""))
    if not repo:
        return None, "", None, None
    info = _gh(f"repos/{repo}")
    branch = info.get("default_branch")
    sha = (_gh(f"repos/{repo}/commits/{branch}") if branch else {}).get("sha")
    if not sha:
        raise FetchError(f"{repo}: no default-branch commit")
    tree_doc = _gh(f"repos/{repo}/git/trees/{sha}?recursive=1")
    if tree_doc.get("truncated") or not isinstance(tree_doc.get("tree"), list):
        raise FetchError(f"{repo}: the file tree at {sha[:8]} came back truncated or unreadable")
    tree = [t["path"] for t in tree_doc["tree"] if t.get("type") == "blob"]
    readme_doc = _gh(f"repos/{repo}/readme?ref={sha}", missing_ok=True)
    readme_path = (readme_doc or {}).get("path")
    readme = base64.b64decode(readme_doc["content"]).decode("utf-8", "replace") if readme_doc else ""
    site = None
    homepage = (info.get("homepage") or "").strip()
    if homepage and _host(homepage) in hosts:
        try:
            site = {"page": homepage, "html": _get(homepage).decode("utf-8", "replace")}
        except Exception as e:  # noqa: BLE001 — unreachable is not "no logo": skip, never fall to a lower rule
            raise FetchError(f"{homepage}: unreachable ({type(e).__name__})") from e
    mark = resolve(repo=repo, sha=sha, fid=fm["id"], name=fm.get("name", ""), tree=tree, readme_path=readme_path,
                   readme=readme, emojis=emojis, site=site, hosts=hosts)
    digest = hashlib.sha256(_get(mark["url"])).hexdigest() if mark and mark["kind"] == "site" else None
    return mark, repo, readme_path, digest


def verify(data_dir: Path) -> list[str]:
    """Every site logo re-fetched: a changed or unreachable image is a line; empty list = all match."""
    problems = []
    for md in sorted(data_dir.glob("*/firmware.md")):
        logo = (_split(md.read_text(encoding="utf-8"))[0] or {}).get("logo") or {}
        if logo.get("kind") != "site":
            continue
        try:
            digest = hashlib.sha256(_get(logo["url"])).hexdigest()
        except Exception as e:  # noqa: BLE001
            problems.append(f"{md.parent.name}: {logo['url']} unreachable ({type(e).__name__})")
            continue
        if digest != logo.get("sha256"):
            problems.append(f"{md.parent.name}: {logo['url']} changed (sha256 {digest[:12]} != {str(logo.get('sha256'))[:12]})")
    return problems


def main(argv=None) -> int:
    import datetime as dt
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", nargs="?", default="resolve", choices=("resolve", "verify"))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--only", nargs="*", help="firmware ids (default: all)")
    args = ap.parse_args(argv)
    data_dir = ROOT / "data" / "firmware"
    if args.command == "verify":
        problems = verify(data_dir)
        print("\n".join(problems) or "all site logos match their stored sha256")
        return 1 if problems else 0
    hosts = load_hosts()
    try:
        emojis = _gh("emojis")
    except FetchError as e:              # without GitHub's list every shortcode mark would read as "none": stop
        print(f"STOP   the emoji list is unreadable, nothing written: {e}")
        return 2
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    for md in sorted(data_dir.glob("*/firmware.md")):
        fid = md.parent.name
        if args.only and fid not in args.only:
            continue
        text = md.read_text(encoding="utf-8")
        fm, _ = _split(text)
        try:
            mark, repo, readme_path, digest = resolve_record(fm, emojis, hosts)
        except Exception as e:  # noqa: BLE001 — one unreadable repo never stops the run, and never clears a logo
            print(f"SKIP   {fid}: {type(e).__name__}: {e}")
            continue
        new = apply(text, mark, repo, readme_path, today, digest)
        what = f"{mark['kind']} {mark.get('url') or mark.get('emoji')}" if mark else "monogram"
        print(f"{'CHANGE' if new != text else 'SAME  '} {fid}: {what}")
        if args.write and new != text:
            md.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
