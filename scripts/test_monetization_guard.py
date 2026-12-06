"""Tests for scripts/monetization_guard.py (SPEC-monetization.md §5): money never touches a record, a recipe status,
ranking, search or SEO. Pure checks on path lists, plus end-to-end runs in throwaway git repos."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import monetization_guard as mg

REPO = Path(__file__).resolve().parent.parent

RECIPE = """---
id: m5cardputer__bruce
type: recipe
board: m5cardputer
firmware: bruce
status: {status}
sources:
- field: '*'
  url: https://github.com/pr3y/Bruce
  verified: '2026-09-01'
---
"""


# --- rule 1: a monetization change touches no fact, ranking, search or SEO path ---------------------------------

@pytest.mark.parametrize("forbidden", [
    "data/recipes/m5cardputer__bruce/recipe.md",
    "data/boards/m5stack/m5cardputer/board.md",
    "data/firmware/bruce/firmware.md",
    "schema/recipe.schema.json",
    "apps/core/src/esp_atlas_core/search.py",
    "apps/core/src/esp_atlas_core/wizard.py",
    "apps/core/src/esp_atlas_core/index_build.py",
    "apps/core/src/esp_atlas_core/frontmatter.py",
    "apps/web/lib/firmware-sort.ts",
    "apps/web/lib/popular-firmware.ts",
    "apps/web/components/TrustTierBadge.tsx",
    "apps/web/lib/format.ts",                      # SEO titles/descriptions
    "jr/demand.py",
])
def test_a_monetization_change_may_not_touch(forbidden):
    errors = mg.check_paths(["apps/web/components/part/WhereToBuy.tsx", forbidden])
    assert errors and forbidden in errors[0]


def test_m1_m3_shaped_diffs_pass():
    m1 = ["SPEC-monetization.md", "SPEC-INDEX.md", "data/buy.json", "schema/buy.schema.json",
          "scripts/buy_resolver.py", "scripts/validate.py", "apps/core/src/esp_atlas_core/buy.py",
          "apps/api/src/esp_atlas_api/main.py", "apps/api/src/esp_atlas_api/models.py",
          "apps/web/lib/buy.ts", "apps/web/components/part/WhereToBuy.tsx", "apps/web/components/part/PartDetailView.tsx",
          "apps/web/app/parts/[id]/page.tsx", "apps/web/lib/api-server.ts", "apps/web/lib/analytics.ts",
          "jr/features.json", ".github/workflows/validate.yml", "scripts/monetization_guard.py"]
    m3 = [".github/FUNDING.yml", "apps/web/lib/donate.ts", "apps/web/components/DonateLink.tsx",
          "apps/web/components/SiteFooter.tsx", "jr/features.json"]
    assert mg.check_paths(m1) == []
    assert mg.check_paths(m3) == []


def test_a_change_with_no_monetization_path_is_not_this_guards_business():
    assert mg.check_paths(["data/recipes/m5cardputer__bruce/recipe.md", "apps/core/src/esp_atlas_core/search.py"]) == []


# --- rule 2: a buy-list change never rides with any other data change --------------------------------------------

def test_buy_json_with_another_data_file_fails_even_without_other_monetization_paths():
    errors = mg.check_paths(["data/buy.json", "data/boards/seeed/xiao-esp32s3/board.md"])
    assert errors and any("data/boards/seeed/xiao-esp32s3/board.md" in e for e in errors)


# --- rule 3: monetization modules import only from their allow-list ----------------------------------------------

@pytest.mark.parametrize("path,source", [
    ("apps/core/src/esp_atlas_core/buy.py", "from esp_atlas_core.search import search\n"),
    ("apps/core/src/esp_atlas_core/buy.py", "import esp_atlas_core.wizard as w\n"),
    ("scripts/buy_resolver.py", "from esp_atlas_core import firmware\n"),
    ("apps/web/lib/buy.ts", 'import { sortFirmware } from "@/lib/firmware-sort";\n'),
    ("apps/web/components/part/WhereToBuy.tsx", 'import TrustTierBadge from "@/components/TrustTierBadge";\n'),
    ("apps/web/components/part/WhereToBuy.tsx", 'const m = await import("@/lib/popular-firmware");\n'),
])
def test_a_monetization_module_importing_ranking_code_fails(path, source):
    errors = mg.check_imports({path: source})
    assert errors and path in errors[0]


def test_newsletter_route_may_import_form_grant_security_boundary():
    source = 'import { consumeFormGrant } from "../../../lib/form-grants.ts";\n'
    assert mg.check_imports({"apps/web/app/api/newsletter/route.ts": source}) == []


def test_the_real_monetization_modules_import_only_allowed_code():
    sources = {p: (REPO / p).read_text(encoding="utf-8") for p in mg.monetization_sources(REPO)}
    assert "apps/core/src/esp_atlas_core/buy.py" in sources and "scripts/buy_resolver.py" in sources
    assert mg.check_imports(sources) == []


# --- end to end, in a throwaway repo ------------------------------------------------------------------------------

def _git(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "data" / "recipes" / "m5cardputer__bruce").mkdir(parents=True)
    (r / "data" / "recipes" / "m5cardputer__bruce" / "recipe.md").write_text(RECIPE.format(status="reported"))
    (r / "apps" / "web" / "components" / "part").mkdir(parents=True)
    (r / "apps" / "web" / "components" / "part" / "WhereToBuy.tsx").write_text('import React from "react";\n')
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@t.t")
    _git(r, "config", "user.name", "t")
    _git(r, "add", ".")
    _git(r, "commit", "-qm", "base")
    return r


def _run(repo: Path) -> int:
    base = _git(repo, "rev-parse", "HEAD~1")
    return mg.main(["--base", base, "--repo", str(repo)])


def test_red_on_a_monetization_pr_that_edits_a_recipe_status(repo, capsys):
    (repo / "data" / "recipes" / "m5cardputer__bruce" / "recipe.md").write_text(RECIPE.format(status="known-good"))
    (repo / "apps" / "web" / "components" / "part" / "WhereToBuy.tsx").write_text('import React from "react";\n// x\n')
    _git(repo, "commit", "-qam", "buy card + a verdict bump")
    assert _run(repo) == 1
    out = capsys.readouterr().out
    assert "::error::" in out and "data/recipes/m5cardputer__bruce/recipe.md" in out and "status" in out


def test_green_on_a_monetization_pr_that_touches_only_its_own_paths(repo, capsys):
    (repo / "apps" / "web" / "components" / "part" / "WhereToBuy.tsx").write_text('import React from "react";\n// x\n')
    _git(repo, "commit", "-qam", "buy card only")
    assert _run(repo) == 0
    assert "::error::" not in capsys.readouterr().out


def test_ci_runs_the_guard_from_the_trusted_tag_against_the_pr():
    """Like every gate since Jr autonomy slice 4: the guard's code comes from `jr-trusted` (a PR cannot edit its own
    guard into passing), it reads the PR checkout, and until the tag carries the script it says it skipped."""
    import yaml
    jobs = yaml.safe_load((REPO / ".github" / "workflows" / "validate.yml").read_text())["jobs"]
    steps = jobs["monetization-guard"]["steps"]
    run = next(s["run"] for s in steps if "monetization_guard.py" in (s.get("run") or ""))
    assert "python3 -I trusted/scripts/monetization_guard.py --repo pr" in run
    assert "if [ -f trusted/scripts/monetization_guard.py ]" in run and "skipped" in run
    pr = next(s for s in steps if (s.get("with") or {}).get("path") == "pr")
    assert pr["with"]["fetch-depth"] == 0
    assert "continue-on-error" not in jobs["monetization-guard"]


def test_the_guard_is_a_human_only_trusted_gate():
    import code_canary as cc
    import trusted_closure as tc
    assert "scripts/monetization_guard.py" in tc.GATES
    assert cc.is_human_only("scripts/monetization_guard.py")


def test_nested_monetization_modules_are_import_checked_too(tmp_path):
    """The path patterns match nested files (fnmatch's * crosses /); the import check must see the same files."""
    page = tmp_path / "apps" / "web" / "app" / "newsletter" / "confirmed" / "page.tsx"
    page.parent.mkdir(parents=True)
    page.write_text('import { search } from "@/lib/firmware-sort";\n')
    found = mg.monetization_sources(tmp_path)
    assert "apps/web/app/newsletter/confirmed/page.tsx" in found
    errors = mg.check_imports({p: (tmp_path / p).read_text() for p in found})
    assert errors and "apps/web/app/newsletter/confirmed/page.tsx" in errors[0]
