"""scripts/funding_check.py (SPEC-monetization.md §3): .github/FUNDING.yml is the site's one source for the donation
links, and the owner's repo variables SPONSORS_URL / KOFI_URL must say the same thing, in both directions."""
from __future__ import annotations

from pathlib import Path

import pytest

import funding_check as fc

REPO = Path(__file__).resolve().parent.parent
BOTH = "github: fcavalcantirj\nko_fi: fcavalcantirj\n"
S = "https://github.com/sponsors/fcavalcantirj"
K = "https://ko-fi.com/fcavalcantirj"


def test_agreement_passes():
    assert fc.check(BOTH, {"SPONSORS_URL": S, "KOFI_URL": K}) == []
    assert fc.check(BOTH, {"SPONSORS_URL": S + "/", "KOFI_URL": K}) == []      # a trailing slash is the same page


@pytest.mark.parametrize("text,env,needle", [
    (BOTH, {"SPONSORS_URL": S}, "KOFI_URL"),                                          # variable removed, key kept
    ("github: fcavalcantirj\n", {"SPONSORS_URL": S, "KOFI_URL": K}, "ko_fi"),        # key removed, variable kept
    (BOTH, {"SPONSORS_URL": "https://github.com/sponsors/someone-else", "KOFI_URL": K}, "SPONSORS_URL"),
    (BOTH, {"SPONSORS_URL": S, "KOFI_URL": "https://ko-fi.com/other"}, "KOFI_URL"),
    (None, {"SPONSORS_URL": S, "KOFI_URL": K}, "FUNDING.yml"),
])
def test_disagreement_fails_in_both_directions(text, env, needle):
    errors = fc.check(text, env)
    assert errors and any(needle in e for e in errors), errors


def test_nothing_on_either_side_is_agreement():
    assert fc.check(None, {}) == []


def test_the_committed_file_matches_the_owners_variables_as_set_on_2026_11_30():
    text = (REPO / ".github" / "FUNDING.yml").read_text(encoding="utf-8")
    assert fc.check(text, {"SPONSORS_URL": S, "KOFI_URL": K}) == []


def test_ci_runs_the_check_from_the_trusted_tag_with_the_owners_variables():
    import yaml
    job = yaml.safe_load((REPO / ".github" / "workflows" / "validate.yml").read_text())["jobs"]["funding-agreement"]
    step = next(s for s in job["steps"] if "funding_check.py" in (s.get("run") or ""))
    assert "python3 -I trusted/scripts/funding_check.py --repo pr" in step["run"]
    assert "if [ -f trusted/scripts/funding_check.py ]" in step["run"] and "skipped" in step["run"]
    assert step["env"] == {"SPONSORS_URL": "${{ vars.SPONSORS_URL }}", "KOFI_URL": "${{ vars.KOFI_URL }}"}
    assert "head.repo.full_name == github.repository" in job["if"]
    assert "continue-on-error" not in job and "continue-on-error" not in step


def test_the_check_is_a_human_only_trusted_gate_that_reads_the_repo_it_is_given(tmp_path, monkeypatch, capsys):
    import code_canary as cc
    import trusted_closure as tc
    assert "scripts/funding_check.py" in tc.GATES and cc.is_human_only("scripts/funding_check.py")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "FUNDING.yml").write_text("github: someone-else\n")
    monkeypatch.setenv("SPONSORS_URL", S)
    monkeypatch.delenv("KOFI_URL", raising=False)
    assert fc.main(["--repo", str(tmp_path)]) == 1
    assert "someone-else" in capsys.readouterr().out
