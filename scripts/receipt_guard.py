#!/usr/bin/env python3
"""Is this tick PR mergeable on its evidence receipts alone? (scripts/receipt_guard.py)

SPEC-jr-review-routing.md §7, phase 2. A tick PR routed `jr-review` adds firmware and recipes; every
recipe Jr writes carries the independent evidence check's receipt in its notes ("Evidence check v3 PASS
— named: the source names m5cardputer-adv"). A person used to read those PRs; 27 a week, hours each.
This guard reads them instead:

  E1  every recipe the PR ADDS carries a `PASS` receipt (UNCERTAIN or none: a person or the agent reviewer);
  E2  every such receipt holds AGAIN when the checker (jr/autoreview.check, the same rules) is re-run here
      on the live upstream: the firmware repo's description, README, root platformio.ini and release
      asset names — a stale or misstated receipt cannot merge;
  E3  the PR edits no existing catalog record (a modified data/**/*.md is a content change the checker
      does not cover) and deletes nothing under data/ — except an append-only chip widening of a firmware
      record whose every added chip a cited build-file line proves when read live now (chip_widening,
      2026-12-11): the line is the board the pinned PlatformIO itself resolves for an env, on a hermetic copy
      of the default branch's one commit (jr/claims_pio.py, jr/requirements-claims.txt; 2026-12-12);
  E4  it adds at least one recipe or one verified chip widening (with nothing verified there is nothing
      this guard can vouch for).

Bookkeeping (ledger, signals, snapshots) is free. Exit 0: eligible (every receipt printed). Exit 1: not
eligible, the rule named. Exit 2: not a `jr/tick-*` branch, or git / upstream unreadable (an unreadable
upstream is never a verdict: the PR simply waits for a person).

    python3 scripts/receipt_guard.py                       # branch and base from the Actions env
    python3 scripts/receipt_guard.py --base origin/main --head HEAD --branch jr/tick-20261117-1900
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from urllib.parse import quote, unquote
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "jr"))
sys.path.insert(0, str(REPO / "apps" / "core" / "src"))

import autoreview  # noqa: E402
import board_alias  # noqa: E402
import claims_pio  # noqa: E402  (PlatformIO's own resolution of a pinned project tree)
import claims_pio_sources  # noqa: E402
from esp_atlas_core.frontmatter import parse_frontmatter_text  # noqa: E402

BRANCH_PREFIX = "jr/tick-"
_RECEIPT = re.compile(r"Evidence check v(\d+) (PASS|UNCERTAIN|FAIL)")
_RECIPE = re.compile(r"^data/recipes/([^/]+)/recipe\.md$")
_OWNER_REPO = re.compile(r"^https?://github\.com/([^/]+)/([^/#?]+)")
_FIRMWARE = re.compile(r"^data/firmware/[^/]+/firmware\.md$")
# ref/path, no query (a `?` in a name is `%3F`); GitHub's line anchor is ASCII digits with no leading zero (`\d` also
# takes U+0662, which `int` reads as 2: lane BLOCK on #2731 round 13)
_BLOB_LINE = re.compile(r"^https://github\.com/([^/]+/[^/]+)/blob/([^#?]+)#L([1-9][0-9]*)\Z")
_BOARD_LINE = re.compile(r"^\s*board\s*=\s*([A-Za-z0-9_.+-]+)\s*(?:[;#].*)?$")
USER_AGENT = "esp-atlas-receipt-guard/1.0 (+https://github.com/fcavalcantirj/esp-atlas)"
TIMEOUT = 15.0


class Unreadable(Exception):
    pass


def _git(repo: Path, *args: str) -> str:
    try:
        p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=120)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise Unreadable(f"git {' '.join(args[:3])}: {e}") from e
    if p.returncode != 0:
        raise Unreadable(f"git {' '.join(args[:3])}: {p.stderr.strip()[:200]}")
    return p.stdout


def default_api(path: str):
    """GET api.github.com/<path> as JSON (the token when Actions provides one)."""
    req = urllib.request.Request(f"https://api.github.com/{path}", headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Unreadable(f"GitHub API {path}: HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise Unreadable(f"GitHub API {path}: {type(e).__name__}") from e


def default_raw(url: str) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Unreadable(f"{url}: HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise Unreadable(f"{url}: {type(e).__name__}") from e


def live_sources(owner_repo: str, api=default_api, raw=default_raw) -> dict:
    """The checker's sources for one firmware repo, read now: description, README, root platformio.ini,
    release asset names. A missing file is an empty source; an unreadable endpoint raises Unreadable."""
    meta = api(f"repos/{owner_repo}") or {}
    readme_doc = api(f"repos/{owner_repo}/readme") or {}
    readme = base64.b64decode(readme_doc.get("content") or "").decode("utf-8", "ignore") if isinstance(readme_doc, dict) else ""
    branch = meta.get("default_branch") or "HEAD"
    pio = raw(f"https://raw.githubusercontent.com/{owner_repo}/{branch}/platformio.ini") or ""
    rels = api(f"repos/{owner_repo}/releases?per_page=10") or []
    assets = [a.get("name", "") for rel in (rels if isinstance(rels, list) else []) if isinstance(rel, dict)
              for a in rel.get("assets") or [] if isinstance(a, dict)]
    return {"description": meta.get("description") or "", "readme": readme, "platformio": pio,
            "assets": " ".join(dict.fromkeys(assets))}


def receipt_of(frontmatter: dict) -> tuple[str, str] | None:
    """(rules version, verdict) from the recipe notes, or None when it carries no receipt."""
    notes = frontmatter.get("notes")
    text = "\n".join(notes) if isinstance(notes, list) else str(notes or "")
    m = _RECEIPT.search(text)
    return (m.group(1), m.group(2)) if m else None


def _typed(value) -> str:
    """A field value with its YAML type kept (1, True and 1.0 differ), for the unchanged-fields comparison."""
    return json.dumps(value, sort_keys=True, default=lambda v: f"<{type(v).__name__}:{v}>")


def _list_of(fm: dict, key: str, kind: type):
    """fm[key] as a list whose items are all `kind`; [] when the key is absent; None when it is anything else,
    an explicit null included."""
    if key not in fm:
        return []
    value = fm[key]
    return list(value) if isinstance(value, list) and all(isinstance(v, kind) for v in value) else None


def _control(text: str) -> bool:
    """A C0 control character or DEL: a browser drops a tab or line break from a link, so a path holding one names a
    different file from the one the link opens (lane BLOCK on #2731 round 10)."""
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text)


def _canonical(path: str) -> bool:
    """A repository path as git stores it: relative, `/`-separated, no empty, `.` or `..` component, no backslash or NUL
    (lane BLOCK on #2731: a raw endpoint that normalises the path would read another file). Checked on `<branch>/<file>`
    before any fetch: a git branch name holds none of these (git check-ref-format), so the check is the file's."""
    parts = path.split("/")
    return bool(path) and "\\" not in path and "\x00" not in path and all(part not in ("", ".", "..") for part in parts)


_GLOB = re.compile(r"[*?\[]")


def _reaches(pattern: str, path: str) -> bool:
    """Whether `glob.glob(pattern, recursive=True)` in the project root could return `path` or a path below it, as a
    refusal on doubt (lane BLOCK on #2731 round 14: a recursive checkout globs inside a submodule, whose files the
    commit's tree does not hold). Only the pattern's literal leading components, case folded, can rule `path` out;
    from its first component with a glob character on, it reaches everything, so no glob rule is modelled at all
    (round 15: lowercasing a whole pattern turned `[!A-Z]` into `[!a-z]`)."""
    pat = [c for c in pattern.split("/") if c not in ("", ".")]
    for i, name in enumerate(c for c in path.split("/") if c):
        if i == len(pat):                                  # the pattern ends above `path`
            return False
        if _GLOB.search(pat[i]):                           # glob from here on: anything below may match
            return True
        if pat[i].lower() != name.lower():
            return False
    return True                                            # `path` itself, or a pattern below it


def default_raw_bytes(url: str) -> bytes | None:
    """GET a raw file as its exact bytes (PlatformIO reads them as UTF-8 itself); None on a 404."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Unreadable(f"{url}: HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise Unreadable(f"{url}: {type(e).__name__}") from e


class _Http:
    """claims_pio_sources' transport over the guard's own readers, JSON answers kept for the run. A file the pinned
    commit's tree lists and the upstream does not serve is no verdict (Unreadable), never a refusal."""

    def __init__(self, api, raw_bytes):
        self.api, self.raw_bytes, self._json = api, raw_bytes, {}

    def json(self, url: str):
        if url not in self._json:
            doc = self.api(url.removeprefix("https://api.github.com/"))
            if doc is None:
                raise Unreadable(f"{url}: 404 at a pinned commit")
            self._json[url] = doc
        return self._json[url]

    def bytes(self, url: str) -> bytes:
        data = self.raw_bytes(url)
        if data is None:
            raise Unreadable(f"{url}: 404 at a pinned commit")
        return data


def _meta(slug: str, api, files: dict) -> dict | None:
    """The repository's metadata (default branch, numeric id), read once per run; None on a 404."""
    key = f"meta:{slug}"
    if key not in files:
        doc = api(f"repos/{slug}")
        files[key] = doc if isinstance(doc, dict) else None
    return files[key]


def _commit(slug: str, ref: str, api, files: dict) -> str | None:
    """The commit `ref` names now, resolved ONCE per run (lane BLOCK on #2731): every file of a widening is read at
    that commit. None when the ref names no commit (a 404); an API that does not answer raises Unreadable."""
    key = f"commit:{slug}@{ref}"
    if key not in files:
        doc = api(f"repos/{slug}/commits/{quote(ref, safe='')}")
        sha = doc.get("sha") if isinstance(doc, dict) else None
        files[key] = sha if isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha) else None
    return files[key]


PROBE = "receipt-guard-probe"     # the board value a cited line is swapped to: PlatformIO must then resolve it


def _boards(project: Path) -> dict:
    """{env: effective board} as PlatformIO resolves the project (claims_pio.resolve_project); an env PlatformIO
    cannot resolve, or a project it cannot read, has none."""
    try:
        res = claims_pio.resolve_project(project)
    except RuntimeError:
        return {}
    except subprocess.TimeoutExpired as e:                    # the probe's timeout is the first resolution's: no verdict
        raise Unreadable(f"PlatformIO did not answer for a probe of {project.name}") from e
    return {env: e["board"].strip() for env, e in (res.get("envs") or {}).items() if isinstance(e.get("board"), str)}


def _resolved(slug: str, sha: str, meta: dict, cited: list[tuple[str, int]], api, raw_bytes, files: dict) -> dict:
    """PlatformIO's own reading of the project at one commit, hermetic, for the lines a widening cites.

    Every `.ini` of the commit's tree is copied (claims_pio_sources.fetch_project_at: a truncated tree, a symlink or
    no root platformio.ini is `refused`) and every other file of the tree is an empty placeholder, so the pinned
    PlatformIO's glob sees the real tree (claims_pio.resolve_project). The project is `refused` whole when its
    structural [platformio] options interpolate or reach outside the tree (claims_pio), when two loaded files set
    the same [platformio] option (which files load would follow the host's glob order), when an extra_configs
    pattern can reach a submodule (its files are not in the commit's tree), when PlatformIO loads a
    file that is not a copied config (a placeholder: its real content was never read), or when a loaded file has a
    lone carriage return (GitHub's line numbers and PlatformIO's would differ). Then each cited `board =` line is
    swapped to PROBE and the project resolved again: `probes[(file, line)]` is every env's board after the swap."""
    key = f"pio:{slug}@{sha}:{sorted(cited)}"
    if key in files:
        return files[key]
    if importlib.util.find_spec("platformio") is None:
        raise Unreadable("PlatformIO is not installed (pip install -r jr/requirements-claims.txt)")
    out = {"refused": "", "loaded": [], "envs": {}, "file_options": {}, "texts": {}, "probes": {}}
    files[key] = out
    http = _Http(api, raw_bytes)
    with tempfile.TemporaryDirectory(prefix="receipt-guard-pio-") as tmp:
        dest = Path(tmp) / "project"
        try:                                           # our transport raises our Unreadable; this one is the commit's
            copied = set(claims_pio_sources.fetch_project_at(http, slug, sha, dest, meta=meta)["blobs"])
        except claims_pio_sources.Unreadable as e:
            out["refused"] = f"the build config cannot be read whole: {e}"
            return out
        tree = http.json(f"https://api.github.com/repos/{slug}/git/trees/{sha}?recursive=1")
        for entry in tree.get("tree") or []:
            p = str(entry.get("path") or "")
            target = (dest / p).resolve()
            if entry.get("type") != "blob" or p in copied or not target.is_relative_to(dest.resolve()) or target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"")
        try:
            res = claims_pio.resolve_project(dest)
        except RuntimeError as e:
            out["refused"] = f"PlatformIO cannot resolve the build config: {str(e)[-200:]}"
            return out
        except subprocess.TimeoutExpired as e:
            raise Unreadable(f"PlatformIO did not answer for {slug}@{sha[:7]}") from e
        out["texts"] = {rel: (dest / rel).read_bytes().decode("utf-8", "replace")   # bytes: no newline translation
                        for rel in res["loaded"] if rel in copied}
        patterns = (res.get("platformio_eff") or {}).get("extra_configs") or []   # PlatformIO's own list, globbed
        gitlinks = [str(e.get("path") or "") for e in tree.get("tree") or []
                    if e.get("type") == "commit" or e.get("mode") == "160000"]
        whole = (claims_pio._structural_inputs(res) + claims_pio._outside_tree(res)
                 + claims_pio._order_conflicts(res, ["platformio"])      # which files load is the host's then
                 + [f"[platformio] extra_configs {pat} can reach the submodule {g}, whose files the commit does not hold"
                    for pat in ([patterns] if isinstance(patterns, str) else patterns) for g in gitlinks
                    if _reaches(str(pat), g)]
                 + [f"PlatformIO loads {rel}, which is not a config file" for rel in res["loaded"] if rel not in copied]
                 + [f"{rel} has a lone carriage return" for rel, t in out["texts"].items() if re.search(r"\r(?!\n)", t)])
        if whole:
            out["refused"] = f"the build config is refused whole: {whole[0]}"
            return out
        out["loaded"], out["envs"], out["file_options"] = res["loaded"], res["envs"], res.get("file_options") or {}
        for file, n in cited:
            text_lines = out["texts"].get(file, "").split("\n")
            bl = _BOARD_LINE.match(text_lines[n - 1]) if file in out["texts"] and 1 <= n <= len(text_lines) else None
            if not bl:
                continue
            line = text_lines[n - 1]
            swapped = list(text_lines)
            swapped[n - 1] = line[:len(line) - len(line.lstrip())] + f"board = {PROBE}" + ("\r" if line.endswith("\r") else "")
            original = (dest / file).read_bytes()
            (dest / file).write_bytes("\n".join(swapped).encode("utf-8"))
            try:
                out["probes"][(file, n)] = _boards(dest)
            finally:
                (dest / file).write_bytes(original)
    return out


def _effective_line(pio: dict, file: str, n: int) -> tuple[str | None, str]:
    """(board id, env) when line `n` of `file` is the board PlatformIO resolves for some env; (None, why) otherwise.

    The line is a `board = <id>` line of a file PlatformIO loads, and some env E resolves `board` to that id, with:
    swapping that one line to PROBE makes E resolve PROBE (PlatformIO itself reads the line as E's board: never a
    continuation, a superseded line or another section's option; lane BLOCK on #2731 round 11); no option of any
    section E uses is set in two loaded files (claims_pio._order_conflicts: glob returns files in the host's order,
    so a second `board`, or an `extends` that picks another base, would make the board the host's; round 12);
    nothing env-, time- or caller-dependent reaches E's board (claims_pio._external)."""
    if pio["refused"]:
        return None, pio["refused"]
    if file not in pio["loaded"] or file not in pio["texts"]:
        return None, f"{file} is not a file PlatformIO loads"
    text_lines = pio["texts"][file].split("\n")
    bl = _BOARD_LINE.match(text_lines[n - 1]) if 1 <= n <= len(text_lines) else None
    if not bl:
        return None, f"{file} line {n} is not a `board =` line now"
    board, probe = bl.group(1), pio["probes"].get((file, n)) or {}
    for env, e in sorted(pio["envs"].items()):
        if e.get("error") or not isinstance(e.get("board"), str) or e["board"].strip() != board:
            continue
        if probe.get(env) != PROBE:
            continue
        if claims_pio._order_conflicts(pio, e.get("sections") or []) or claims_pio._external(e):
            continue
        return board, env
    return None, f"{file} line {n} `board = {board}` is not the board PlatformIO resolves for any env"


def chip_widening(repo: Path, old_rev: str, head: str, path: str, *, catalog: dict, files: dict, api=default_api,
                  raw_bytes=default_raw_bytes) -> tuple[list[str] | None, str]:
    """E3's one exception (2026-12-11, SPEC-jr-review-routing.md §7): an append-only chip widening of an existing
    firmware record — what stage_boardmap writes through writers.merge_socs — verified here on the live upstream.
    The body and every field but `socs`/`sources` are unchanged, `socs` only grows, `sources` keeps every row and
    only appends `field: socs` rows, every appended row cites a line of the firmware's own repository, at its
    default branch, that PlatformIO itself resolves as some env's board at the one commit that branch names now
    (`_resolved`, `_effective_line`), whose chip (board_alias.resolve_token against the catalog) is an added chip,
    and every added chip has such a line. Every check of the link itself runs before any fetch. A field added,
    removed, set to null or changed in type counts as changed; a `socs` or `sources` value of the wrong shape (null
    included) is a refusal. Returns (receipt lines, "") when it holds, (None, why) otherwise; an upstream that does
    not answer raises Unreadable: no verdict."""
    if not _FIRMWARE.match(path):
        return None, "not a firmware record"
    old, old_body = parse_frontmatter_text(_git(repo, "show", f"{old_rev}:{path}"))
    new, new_body = parse_frontmatter_text(_git(repo, "show", f"{head}:{path}"))
    if old_body != new_body:
        return None, "body changed"
    other = sorted(k for k in set(old) | set(new)
                   if k not in ("socs", "sources") and ((k in old) != (k in new) or _typed(old.get(k)) != _typed(new.get(k))))
    if other:
        return None, f"fields changed: {', '.join(other)}"
    old_socs, new_socs = _list_of(old, "socs", str), _list_of(new, "socs", str)
    if old_socs is None or new_socs is None:
        return None, "socs is not a list of chips"
    if not set(old_socs) <= set(new_socs):
        return None, "a chip removed"
    added = sorted(set(new_socs) - set(old_socs))
    old_src, new_src = _list_of(old, "sources", dict), _list_of(new, "sources", dict)
    if old_src is None or new_src is None:
        return None, "sources is not a list of rows"
    if new_src[:len(old_src)] != old_src:
        return None, "an existing source row changed"
    appended = new_src[len(old_src):]
    if not added or not appended:
        return None, "no chip added with its source"
    if any(not isinstance(r, dict) or r.get("field") != "socs" for r in appended):
        return None, "an appended source row is not a socs row"
    m = _OWNER_REPO.match(str(new.get("url") or ""))
    canon = f"{m.group(1)}/{m.group(2)}" if m else None    # the repository as the record names it: one identity
    own = canon.lower() if canon else None
    rows = []
    for r in appended:                                        # every check of the link itself, before any fetch
        url = str(r.get("url") or "")
        if _control(url):                                     # literal
            return None, f"{url!r} holds a control character: the link opens another file"
        b = _BLOB_LINE.match(url)
        if not b or b.group(1).lower() != own:
            return None, f"{url} is not a line of the firmware's own repository"
        if "%2f" in b.group(2).lower():                       # a component never holds `/`: a second spelling
            return None, f"{url} spells a path separator as %2F: which ref and file it opens is GitHub's guess"
        if "/" not in b.group(2):                             # round 13: nothing to split into a ref and a file
            return None, f"{url} names no file after its ref"
        try:                                                  # never a lossy decode: two spellings, one file
            rest = unquote(b.group(2), encoding="utf-8", errors="strict")
        except UnicodeDecodeError:
            return None, f"{url} does not name a UTF-8 repository path"
        if _control(rest):                                    # encoded
            return None, f"{url} holds a control character: the link opens another file"
        if not _canonical(rest):
            return None, f"{rest} is not a canonical repository path"
        rows.append((url, rest, int(b.group(3))))
    meta = _meta(canon, api, files)
    branch = meta.get("default_branch") if meta else None
    if not isinstance(branch, str) or not branch.strip():
        return None, f"{canon} names no default branch"
    sha = _commit(canon, branch, api, files)                  # every read below is at this one commit
    if sha is None:
        return None, f"{canon}@{branch} resolves to no commit"
    cited = []
    for url, rest, n in rows:
        if not rest.startswith(branch + "/"):                 # one branch, read whole, so one commit proves it all
            return None, f"{url} does not cite the default branch {branch}: one commit must prove it all"
        cited.append((rest[len(branch) + 1:], n))
    pio = _resolved(canon, sha, meta, cited, api, raw_bytes, files)
    proven, lines = set(), []
    for file, n in cited:
        board, env = _effective_line(pio, file, n)
        if board is None:
            return None, env
        hit = board_alias.resolve_token(board, boards=catalog) or {}
        chip = (catalog.get(hit["atlas_id"]) or {}).get("soc") if hit.get("atlas_id") else hit.get("soc")
        if chip not in added:
            return None, f"{file} line {n} names {board} ({chip}), not an added chip"
        proven.add(chip)
        lines.append(f"E3 {path}: {chip} verified live — {file}#L{n} `board = {board}` (PlatformIO env {env} at {sha[:7]})")
    missing = [c for c in added if c not in proven]
    if missing:
        return None, f"{', '.join(missing)} not proven by a cited line"
    return lines, ""


def check(repo: Path, *, base: str, head: str, branch: str, api=default_api, raw=default_raw,
          catalog: dict | None = None, raw_bytes=default_raw_bytes) -> tuple[list[str], list[str]]:
    """(problems, receipt lines). Raises Unreadable when git, the catalog or an upstream cannot be read."""
    if not (branch or "").startswith(BRANCH_PREFIX):
        raise Unreadable(f"{branch!r} is not a {BRANCH_PREFIX}* branch")
    catalog = catalog if catalog is not None else board_alias.atlas_boards(repo)
    problems, lines = [], [f"tick PR on {branch}: {base}...{head}"]
    changes = [(ln.split("\t")[0][0], ln.split("\t")[-1]) for ln in _git(repo, "diff", "--name-status", "--no-renames", f"{base}...{head}").split("\n") if ln.strip()]
    added_recipes = [p for s, p in changes if s == "A" and _RECIPE.match(p)]
    edited = sorted(p for s, p in changes if s == "M" and p.startswith("data/") and p.endswith(".md"))
    deleted = sorted(p for s, p in changes if s == "D" and p.startswith("data/"))
    widened, unverified, files = [], [], {}
    old_rev = _git(repo, "merge-base", base, head).strip() if edited else ""
    for path in edited:
        ok, why = chip_widening(repo, old_rev, head, path, catalog=catalog, files=files, api=api, raw_bytes=raw_bytes)
        if ok is None:
            unverified.append(f"{path} ({why})")
        else:
            widened.append(path)
            lines += ok
    if unverified:
        problems.append(f"E3 existing record(s) edited: {', '.join(unverified[:5])}")
    if deleted:
        problems.append(f"E3 data deleted: {', '.join(deleted[:5])}")
    if not added_recipes and not widened:
        problems.append("E4 no recipe added: nothing receipted to vouch for")
    checked: dict[str, dict] = {}
    for path in added_recipes:
        fm, _ = parse_frontmatter_text(_git(repo, "show", f"{head}:{path}"))
        rec = receipt_of(fm)
        board, fw = fm.get("board"), fm.get("firmware")
        if rec is None:
            problems.append(f"E1 {path}: no evidence receipt")
            continue
        version, verdict = rec
        if verdict != autoreview.PASS:
            problems.append(f"E1 {path}: receipt v{version} {verdict}, not PASS")
            continue
        try:
            fw_fm, _ = parse_frontmatter_text(_git(repo, "show", f"{head}:data/firmware/{fw}/firmware.md"))
        except Unreadable:
            problems.append(f"E2 {path}: firmware record data/firmware/{fw}/firmware.md not at {head}")
            continue
        m = _OWNER_REPO.match(str(fw_fm.get("url") or ""))
        if not m:
            problems.append(f"E2 {path}: firmware url is not a github.com repository")
            continue
        owner_repo = f"{m.group(1)}/{m.group(2)}"
        if owner_repo not in checked:
            checked[owner_repo] = live_sources(owner_repo, api=api, raw=raw)
        v = autoreview.check(board, checked[owner_repo], catalog)
        why = (v.reasons or [""])[0]
        if v.verdict != autoreview.PASS:
            problems.append(f"E2 {path}: receipt v{version} PASS, but the live re-check is {v.verdict} (rules v{v.rules_version}): {why}")
            continue
        lines.append(f"E1/E2 {path}: receipt v{version} PASS; live re-check v{v.rules_version} PASS — {why}")
    lines.append("E3 no existing record edited, nothing deleted" if not (edited or deleted) else
                 "E3 nothing deleted; every edit is a chip widening verified live" if not (unverified or deleted) else "E3 see above")
    return problems, lines


def default_base() -> str:
    ref = os.environ.get("GITHUB_BASE_REF")
    return f"origin/{ref}" if ref else "origin/main"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=str(REPO))
    ap.add_argument("--base", default=None)
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--branch", default=None)
    ap.add_argument("--report-only", action="store_true",
                    help="print the verdict and exit 0 whatever it is (the CI job: the tick canary recomputes it)")
    a = ap.parse_args(argv)
    repo = Path(a.repo)
    try:
        branch = a.branch or os.environ.get("GITHUB_HEAD_REF") or _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
        problems, lines = check(repo, base=a.base or default_base(), head=a.head, branch=branch)
    except Unreadable as e:
        print(f"receipt guard: cannot read: {e}", file=sys.stderr)
        return 0 if a.report_only else 2
    for ln in lines:
        print(f"  {ln}")
    if problems:
        print("\nNOT ELIGIBLE on receipts alone:")
        for p in problems:
            print(f"  ✗ {p}")
        return 0 if a.report_only else 1
    print("\n✓ receipt guard: every added recipe carries a PASS receipt that holds on the live upstream")
    return 0


if __name__ == "__main__":
    sys.exit(main())
