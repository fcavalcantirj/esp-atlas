"""`tested` on a recipe: the hardware lab's cited fact (docs/handovers/2026-11-30-jr-hardware-lab, S2).

`boots|broken`, `via: lab`, the exact asset (URL + sha256 + offset), the board's serial, an immutable log URL (a raw URL
at a 40-hex commit sha in this repo), the capture length and the reset count. Cite-or-omit: `tested.asset_url` and
`tested.log_url` each need a sources[] row whose url IS that value."""
from __future__ import annotations

from pathlib import Path

import pytest

from esp_atlas_core.frontmatter import parse_frontmatter_text
from esp_atlas_core.validate import validate_frontmatter

FIX = Path(__file__).resolve().parents[3] / "scripts" / "fixtures" / "lab"


def fm(name="head_recipe.md"):
    return parse_frontmatter_text((FIX / name).read_text())[0]


def errors(doc):
    return validate_frontmatter(doc, "recipe")["errors"]


def test_a_lab_tested_recipe_with_its_sources_is_valid():
    assert errors(fm()) == []


def test_a_recipe_without_tested_is_still_valid():
    assert errors(fm("base_recipe.md")) == []


@pytest.mark.parametrize("field", ["tested.asset_url", "tested.log_url"])
def test_tested_without_the_source_row_citing_that_url_is_refused(field):
    doc = fm()
    doc["sources"] = [s for s in doc["sources"] if s.get("field") != field]
    assert any(field in e for e in errors(doc))


@pytest.mark.parametrize("key,value", [("status", "works"), ("via", "physical"), ("sha256", "ABC"),
                                       ("log_url", "https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/main/docs/lab/x.log"),
                                       ("log_url", "https://example.com/" + "a" * 40 + "/docs/lab/x.log"),
                                       ("asset_url", "http://github.com/x.bin"), ("resets", -1), ("offset", "16")])
def test_a_bad_tested_value_is_refused(key, value):
    doc = fm()
    doc["tested"] = {**doc["tested"], key: value}
    for s in doc["sources"]:
        if s.get("field") == f"tested.{key}":
            s["url"] = value
    assert errors(doc)


def test_tested_may_not_carry_extra_keys():
    doc = fm()
    doc["tested"] = {**doc["tested"], "works": True}
    assert errors(doc)
