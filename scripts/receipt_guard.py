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
      2026-12-11);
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
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, unquote
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "jr"))
sys.path.insert(0, str(REPO / "apps" / "core" / "src"))

import autoreview  # noqa: E402
import board_alias  # noqa: E402
import derive  # noqa: E402  (PlatformIO's extra_configs, read the way the producer reads them)
from esp_atlas_core.frontmatter import parse_frontmatter_text  # noqa: E402

BRANCH_PREFIX = "jr/tick-"
_RECEIPT = re.compile(r"Evidence check v(\d+) (PASS|UNCERTAIN|FAIL)")
_RECIPE = re.compile(r"^data/recipes/([^/]+)/recipe\.md$")
_OWNER_REPO = re.compile(r"^https?://github\.com/([^/]+)/([^/#?]+)")
_FIRMWARE = re.compile(r"^data/firmware/[^/]+/firmware\.md$")
_BLOB_LINE = re.compile(r"^https://github\.com/([^/]+/[^/]+)/blob/([^#?]+)#L(\d+)$")  # ref/path, no query: a `?` in a name is `%3F`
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


def _build_config(slug: str, ref: str, file: str, raw, files: dict) -> str | None:
    """None when `file` takes part in the PlatformIO project at `ref`: the root `platformio.ini`, or an `.ini` file
    that the root file's `[platformio] extra_configs`, read live now, includes (PlatformIO merges those into the
    project; jr/derive.py reads them the same way, with the same glob rules); otherwise the refusal. Documentation
    never counts, whatever the glob says. A root with an entry outside the supported form (derive.include_form)
    refuses every row, its own lines included: a file that entry includes may set the cited env's board again, and
    the producer derives nothing from such a root (lane BLOCK on #2731 round 10)."""
    globs = [str(g) for g in derive.parse_platformio(_read(slug, ref, "platformio.ini", raw, files) or "").get("extra_configs") or []]
    odd = [g for g in globs if derive.include_form(g) is None]
    if odd:
        return f"extra_configs entry {odd[0]!r} is outside the supported form: the build config cannot be read whole"
    if file == "platformio.ini" or (file.endswith(".ini") and any(derive.config_includes(g, file) for g in globs)):
        return None
    return f"{file} is neither the root platformio.ini nor a file its extra_configs includes"


def _control(text: str) -> bool:
    """A C0 control character or DEL: a browser drops a tab or line break from a link, so a path holding one names a
    different file from the one the link opens (lane BLOCK on #2731 round 10)."""
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text)


def _canonical(path: str) -> bool:
    """A repository path as git stores it: relative, `/`-separated, no empty, `.` or `..` component, no backslash or NUL
    (lane BLOCK on #2731: `*` matches `..` as text, and a raw endpoint that normalises the path would read a file
    outside the included directory)."""
    parts = path.split("/")
    return bool(path) and "\\" not in path and "\x00" not in path and all(part not in ("", ".", "..") for part in parts)


def _read(slug: str, sha: str, path: str, raw, files: dict) -> str | None:
    """One file of the upstream at one commit (a repository path, URL-encoded for the fetch), read once per run."""
    key = f"https://raw.githubusercontent.com/{slug}/{sha}/{quote(path, safe='/')}"
    if key not in files:
        files[key] = raw(key)
    return files[key]


def _default_branch(slug: str, api, files: dict) -> str | None:
    """The repository's default branch, the ref the producer derives and cites at (derive.derive). A widening must
    cite it: one branch, read whole (`release/v1` is one ref), one commit. None when the repository does not answer
    with one (a 404); an API that does not answer raises Unreadable (no verdict)."""
    key = f"branch:{slug}"
    if key not in files:
        doc = api(f"repos/{slug}")
        name = doc.get("default_branch") if isinstance(doc, dict) else None
        files[key] = name if isinstance(name, str) and name.strip() else None
    return files[key]


def _commit(slug: str, ref: str, api, files: dict) -> str | None:
    """The commit `ref` names now, resolved ONCE per run (lane BLOCK on #2731): every read of a widening is at that
    commit, so an include list and a board line can never come from two revisions of a moving branch. None when the
    ref names no commit (a 404); an API that does not answer raises Unreadable (no verdict)."""
    if re.fullmatch(r"[0-9a-f]{40}", ref):
        return ref
    key = f"commit:{slug}@{ref}"
    if key not in files:
        doc = api(f"repos/{slug}/commits/{quote(ref, safe='')}")
        sha = doc.get("sha") if isinstance(doc, dict) else None
        files[key] = sha if isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha) else None
    return files[key]


def chip_widening(repo: Path, old_rev: str, head: str, path: str, *, raw, catalog: dict, files: dict,
                  api=default_api) -> tuple[list[str] | None, str]:
    """E3's one exception (2026-12-11, SPEC-jr-review-routing.md §7): an append-only chip widening of an existing
    firmware record — what stage_boardmap writes through writers.merge_socs — verified here on the live upstream.
    The body and every field but `socs`/`sources` are unchanged, `socs` only grows, `sources` keeps every row and
    only appends `field: socs` rows, every appended row cites a line of the firmware's own repository that, read
    now, is a `board = <id>` line whose chip (board_alias.resolve_token against the catalog) is an added chip, and
    every added chip has such a line. The cited file is the repository's root `platformio.ini` or an `.ini` its live
    `extra_configs` includes (`_build_config`), both read at the one commit the default branch every row must cite resolves to (`_commit`), never
    documentation or a stray file; a field added, removed, set to null or changed in type counts as changed; a `socs` or `sources`
    value of the wrong shape (null included) is a refusal. Returns (receipt lines, "") when it holds, (None, why) otherwise; a cited
    file that cannot be read (not a 404) raises Unreadable: no verdict."""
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
    canon = f"{m.group(1)}/{m.group(2)}" if m else None    # the repository as the record names it
    own = canon.lower() if canon else None
    proven, lines = set(), []
    branch = _default_branch(canon, api, files) if canon else None
    for r in appended:
        url = str(r.get("url") or "")
        if _control(url):                                     # literal, before any match or decode
            return None, f"{url!r} holds a control character: the link opens another file"
        b = _BLOB_LINE.match(url)
        if not b or b.group(1).lower() != own:
            return None, f"{url} is not a line of the firmware's own repository"
        if branch is None:
            return None, f"{canon} names no default branch"
        try:                                                  # never a lossy decode: two spellings, one file
            rest = unquote(b.group(2), encoding="utf-8", errors="strict")
        except UnicodeDecodeError:
            return None, f"{url} does not name a UTF-8 repository path"
        if _control(rest):                                    # encoded: no path the producer cites holds one
            return None, f"{url} holds a control character: the link opens another file"
        if not rest.startswith(branch + "/"):                 # one branch, read whole, so one commit proves it all
            return None, f"{url} does not cite the default branch {branch}: one commit must prove it all"
        file = rest[len(branch) + 1:]
        if not _canonical(file):
            return None, f"{file} is not a canonical repository path"
        slug, n = canon, int(b.group(3))                      # one identity: the record's own spelling of its repo
        sha = _commit(slug, branch, api, files)               # every read below is at this one commit
        if sha is None:
            return None, f"{slug}@{branch} resolves to no commit"
        why = _build_config(slug, sha, file, raw, files)      # the root build config or a file it includes
        if why:
            return None, why
        text_lines = (_read(slug, sha, file, raw, files) or "").split("\n")
        bl = _BOARD_LINE.match(text_lines[n - 1]) if 1 <= n <= len(text_lines) else None
        if not bl:
            return None, f"{file} line {n} is not a `board =` line now"
        hit = board_alias.resolve_token(bl.group(1), boards=catalog) or {}
        chip = (catalog.get(hit["atlas_id"]) or {}).get("soc") if hit.get("atlas_id") else hit.get("soc")
        if chip not in added:
            return None, f"{file} line {n} names {bl.group(1)} ({chip}), not an added chip"
        proven.add(chip)
        lines.append(f"E3 {path}: {chip} verified live — {file}#L{n} `board = {bl.group(1)}`")
    missing = [c for c in added if c not in proven]
    if missing:
        return None, f"{', '.join(missing)} not proven by a cited line"
    return lines, ""


def check(repo: Path, *, base: str, head: str, branch: str, api=default_api, raw=default_raw,
          catalog: dict | None = None) -> tuple[list[str], list[str]]:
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
        ok, why = chip_widening(repo, old_rev, head, path, raw=raw, catalog=catalog, files=files, api=api)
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
