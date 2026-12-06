#!/usr/bin/env python3
"""Monetization guard (scripts/monetization_guard.py, SPEC-monetization.md §5).

Owner's rule: payment buys speed or placement, never a compatibility verdict. On every PR, offline:

  1. A diff that touches a MONETIZATION path changes no catalog record (data/** other than data/buy.json, so no
     recipe status), no schema other than schema/buy.schema.json, no ranking/search/tier path, no SEO path and no
     Jr code (jr/features.json, the feature-usage map, is the one Jr file it may add a row to).
  2. A diff that touches data/buy.json changes no other data/** path, whoever opened it.
  3. Every monetization source module imports only from its allow-list (checked on the files as they are at HEAD).

The path lists below are the registry; changing one is a reviewed edit of this file, which is itself a
monetization path.

Usage in CI (job `monetization-guard`, fetch-depth 0):
    python3 scripts/monetization_guard.py                    # base origin/$GITHUB_BASE_REF, else origin/main
Locally:
    python3 scripts/monetization_guard.py --base origin/main
Exit 0 when clean; 1 with ::error:: lines.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Paths that exist for monetization (M1 where to buy, M2 newsletter, M3 donations, M4 this guard).
MONETIZATION = [
    "SPEC-monetization.md",
    "data/buy.json",
    "schema/buy.schema.json",
    ".github/FUNDING.yml",
    "scripts/buy_resolver.py", "scripts/test_buy_resolver.py", "scripts/fixtures/buy/*",
    "scripts/monetization_guard.py", "scripts/test_monetization_guard.py",
    "scripts/newsletter_digest.py", "scripts/test_newsletter_digest.py", "scripts/fixtures/newsletter/*",
    "scripts/test_validate_buy.py",
    "apps/core/src/esp_atlas_core/buy.py", "apps/core/tests/test_buy.py",
    "apps/api/tests/test_buy_endpoint.py",
    "apps/web/lib/buy.ts", "apps/web/lib/buy.test.ts",
    "apps/web/lib/donate.ts", "apps/web/lib/donate.test.ts",
    "apps/web/lib/newsletter*", "apps/web/lib/newsletter/*",
    "apps/web/components/part/WhereToBuy.tsx",
    "apps/web/components/DonateLink.tsx",
    "apps/web/components/NewsletterSignup.tsx",
    "apps/web/app/api/newsletter/*",
    "apps/web/app/newsletter/*",
    "apps/web/tests/browser/where-to-buy.spec.ts", "apps/web/tests/browser/donate.spec.ts",
    "apps/web/tests/browser/newsletter.spec.ts", "apps/web/tests/fixtures/newsletter-provider.mjs",
]

# What a monetization change may never touch: ranking, search, ordering, trust tiers, SEO text, Jr's logic.
RANKING_SEARCH_SEO = [
    "apps/core/src/esp_atlas_core/search.py", "apps/core/src/esp_atlas_core/wizard.py",
    "apps/core/src/esp_atlas_core/firmware_search.py", "apps/core/src/esp_atlas_core/firmware.py",
    "apps/core/src/esp_atlas_core/index_build.py", "apps/core/src/esp_atlas_core/frontmatter.py",
    "apps/core/src/esp_atlas_core/facets.py", "apps/core/src/esp_atlas_core/floor.py",
    "apps/core/src/esp_atlas_core/db.py", "apps/core/src/esp_atlas_core/intent.py",
    "apps/core/src/esp_atlas_core/build_guide.py", "apps/core/src/esp_atlas_core/run_guide.py",
    "apps/core/src/esp_atlas_core/examples.py", "apps/core/src/esp_atlas_core/faq.py",
    "apps/web/lib/firmware-sort.ts", "apps/web/lib/popular-firmware.ts", "apps/web/lib/firmware-filters.ts",
    "apps/web/lib/home-response.ts", "apps/web/lib/recipe-rows.ts", "apps/web/lib/popularity-*",
    "apps/web/lib/format.ts", "apps/web/lib/structured-data.ts", "apps/web/lib/faq.ts",
    "apps/web/lib/sitemap-*", "apps/web/app/sitemap.ts", "apps/web/app/robots.ts",
    "apps/web/components/TrustTierBadge.tsx", "apps/web/components/HomeView.tsx",
    "apps/web/components/ExamplesGrid.tsx", "apps/web/components/PopularityGlance.tsx",
    "apps/web/components/FirmwareBrowseList.tsx", "apps/web/components/FirmwareCard.tsx",
    "apps/web/components/RecipeGroupList.tsx", "apps/web/components/ResultsPanel.tsx",
    "scripts/seo_titles.py",
]

# Imports a monetization module may use. Python: the stdlib plus these; TypeScript: exactly these specifiers.
PY_ALLOWED = {"jsonschema", "yaml", "esp_atlas_core.buy", "esp_atlas_core.paths", "esp_atlas_core.frontmatter",
              "monetization_guard", "buy_resolver"}
TS_ALLOWED = {"react", "react-dom", "next", "@/lib/analytics", "@/lib/buy", "@/lib/donate", "@/lib/site", "@/lib/consent",
              "@/lib/newsletter", "@/components/part/WhereToBuy", "@/components/DonateLink",
              "@/components/NewsletterSignup"}
TS_ALLOWED_PREFIXES = ("next/", "@/lib/newsletter/", "node:")
TS_ALLOWED_RELATIVE_TARGETS = {"apps/web/lib/form-grants.ts"}
_SOURCE_EXT = (".py", ".ts", ".tsx", ".mjs")


def _match(path: str, patterns) -> bool:
    return any(path == p or fnmatch.fnmatchcase(path, p) for p in patterns)


def is_monetization(path: str) -> bool:
    return _match(path, MONETIZATION)


def _forbidden_reason(path: str) -> str | None:
    if path.startswith("data/") and path != "data/buy.json":
        if path.startswith("data/recipes/"):
            return "a recipe (its `status` is the compatibility verdict)"
        return "a catalog record"
    if path.startswith("schema/") and path != "schema/buy.schema.json":
        return "a fact schema"
    if _match(path, RANKING_SEARCH_SEO):
        return "ranking / search / tier / SEO code"
    if path.startswith("jr/") and path != "jr/features.json":
        return "Jr's code"
    return None


def check_paths(changed: list[str]) -> list[str]:
    """Rules 1 and 2 on the diff's changed paths."""
    errors = []
    money = [p for p in changed if is_monetization(p)]
    if money:
        for path in changed:
            reason = _forbidden_reason(path)
            if reason:
                errors.append(f"{path}: a monetization change ({money[0]}) may not touch {reason}")
    if "data/buy.json" in changed:
        for path in changed:
            if path.startswith("data/") and path != "data/buy.json":
                msg = f"{path}: data/buy.json changes alone; no other data/ file rides with it"
                if not any(e.startswith(f"{path}:") for e in errors):
                    errors.append(msg)
    return errors


def _py_imports(source: str) -> list[str]:
    out = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            out += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.append(node.module)
            if node.module == "esp_atlas_core":
                out += [f"esp_atlas_core.{a.name}" for a in node.names]
    return out


_TS_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+|\brequire\s*\(\s*)["']([^"']+)["']""")


def _py_allowed(name: str) -> bool:
    top = name.split(".")[0]
    if name in PY_ALLOWED or name == "esp_atlas_core":
        return True
    if top == "esp_atlas_core":
        return False
    return top in sys.stdlib_module_names or top in PY_ALLOWED


def _ts_allowed(spec: str, path: str) -> bool:
    if spec.startswith("."):
        target = os.path.normpath(os.path.join(os.path.dirname(path), spec))
        return target in TS_ALLOWED_RELATIVE_TARGETS or \
            any(is_monetization(target + ext) for ext in ("", ".ts", ".tsx")) or \
            any(is_monetization(f"{target}/index{ext}") for ext in (".ts", ".tsx"))
    return spec in TS_ALLOWED or spec.startswith(TS_ALLOWED_PREFIXES)


def check_imports(sources: dict[str, str]) -> list[str]:
    """Rule 3: {repo path: file text} of monetization source modules."""
    errors = []
    for path, text in sorted(sources.items()):
        if path.endswith(".py"):
            try:
                names = _py_imports(text)
            except SyntaxError as e:
                errors.append(f"{path}: cannot parse ({e.msg})")
                continue
            bad = [n for n in names if not _py_allowed(n)]
        else:
            bad = [s for s in _TS_IMPORT.findall(text) if not _ts_allowed(s, path)]
        for name in bad:
            errors.append(f"{path}: imports {name!r}, outside the monetization allow-list")
    return errors


def monetization_sources(repo: Path = REPO) -> list[str]:
    """The monetization source modules present at HEAD (tests and fixtures excluded). Matched exactly like the path
    rules (fnmatch, whose * crosses /), so a nested page or route under a monetization folder is import-checked too."""
    out = set()
    for pattern in MONETIZATION:
        literal = re.split(r"[*?\[]", pattern, maxsplit=1)[0]
        root = repo / (literal if "*" not in pattern and "?" not in pattern else literal.rsplit("/", 1)[0])
        candidates = [root] if root.is_file() else ([p for p in root.rglob("*") if "node_modules" not in p.parts]
                                                     if root.is_dir() else [])
        for p in candidates:
            rel = p.relative_to(repo).as_posix()
            if p.is_file() and _match(rel, [pattern]) and rel.endswith(_SOURCE_EXT) \
                    and not re.search(r"(^|/)test_|\.test\.|\.spec\.|/fixtures/", rel):
                out.add(rel)
    return sorted(out)


def _git(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="SPEC-monetization.md §5: money never touches facts, ranking or SEO")
    ap.add_argument("--base", default=None, help="base ref (default origin/$GITHUB_BASE_REF, else origin/main)")
    ap.add_argument("--repo", type=Path, default=REPO)
    args = ap.parse_args(argv)
    base = args.base or (f"origin/{os.environ['GITHUB_BASE_REF']}" if os.environ.get("GITHUB_BASE_REF") else "origin/main")
    diff = _git("diff", "--name-only", "--no-renames", f"{base}...HEAD", cwd=args.repo)
    if diff.returncode != 0:
        print(f"::error::monetization guard: cannot diff {base}...HEAD: {(diff.stderr or '').strip()[:200]}")
        return 1
    changed = [line for line in diff.stdout.splitlines() if line.strip()]
    errors = check_paths(changed)
    sources = {}
    for rel in monetization_sources(args.repo):
        sources[rel] = (args.repo / rel).read_text(encoding="utf-8")
    errors += check_imports(sources)
    for e in errors:
        print(f"::error::monetization guard: {e}")
    money = sum(1 for p in changed if is_monetization(p))
    print(f"monetization guard: {len(changed)} changed path(s), {money} monetization, "
          f"{len(sources)} module(s) import-checked, {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
