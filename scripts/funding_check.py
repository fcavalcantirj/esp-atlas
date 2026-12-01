#!/usr/bin/env python3
"""FUNDING.yml ↔ repo variables agreement (scripts/funding_check.py, SPEC-monetization.md §3).

The site's donation links come from .github/FUNDING.yml (a Vercel build cannot read GitHub Actions variables). The
owner declared the same links as the repo variables SPONSORS_URL and KOFI_URL. This check fails when the two disagree
in either direction: a variable without its FUNDING.yml key, a key without its variable, or a different handle.

CI (job `funding-agreement`, same-repo pull requests and main; a trusted gate run from the `jr-trusted` tag):
    SPONSORS_URL=${{ vars.SPONSORS_URL }} KOFI_URL=${{ vars.KOFI_URL }} python3 -I trusted/scripts/funding_check.py --repo pr
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FUNDING = REPO / ".github" / "FUNDING.yml"
HANDLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,38}$")
# key in FUNDING.yml -> (repo variable, URL the site builds from the handle)
PLATFORMS = {"github": ("SPONSORS_URL", "https://github.com/sponsors/{}"), "ko_fi": ("KOFI_URL", "https://ko-fi.com/{}")}


def _handle(raw: str) -> str | None:
    v = re.sub(r"\s+#.*$", "", raw).strip()
    m = re.fullmatch(r"\[(.*)\]", v)
    if m:
        items = [s.strip() for s in m.group(1).split(",") if s.strip()]
        if len(items) != 1:
            return None
        v = items[0]
    v = re.sub(r"^(['\"])(.*)\1$", r"\2", v)
    return v if HANDLE.match(v) else None


def parse_funding(text: str | None) -> dict[str, str]:
    """The same reading as apps/web/lib/donate.ts parseFunding."""
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        m = re.match(r"^(github|ko_fi):(.*)$", line)
        if m and (h := _handle(m.group(2))):
            out[m.group(1)] = h
    return out


def _norm(url: str) -> str:
    return (url or "").strip().rstrip("/")


def check(text: str | None, env: dict) -> list[str]:
    funding = parse_funding(text)
    errors = []
    for key, (var, template) in PLATFORMS.items():
        declared = _norm(env.get(var, ""))
        built = template.format(funding[key]) if key in funding else ""
        if declared and not built:
            errors.append(f"repo variable {var}={declared} but .github/FUNDING.yml has no `{key}` handle: "
                          "the site would show no link (add the key, or delete the variable)")
        elif built and not declared:
            errors.append(f".github/FUNDING.yml `{key}` builds {built} but the repo variable {var} is not set "
                          "(set it, or remove the key)")
        elif built and declared != built:
            errors.append(f"repo variable {var}={declared} but .github/FUNDING.yml `{key}` builds {built}")
    return errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="FUNDING.yml and the repo variables name the same donation pages")
    ap.add_argument("--repo", type=Path, default=REPO, help="the checkout whose .github/FUNDING.yml is read")
    args = ap.parse_args(argv)
    funding = args.repo / ".github" / "FUNDING.yml"
    text = funding.read_text(encoding="utf-8") if funding.exists() else None
    errors = check(text, os.environ)
    for e in errors:
        print(f"::error::funding: {e}")
    print(f"funding check: {len(errors)} disagreement(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
