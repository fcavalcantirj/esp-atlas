"""Unit behavior of esp_atlas_core.examples.generate_examples.

The G7 no-dead-examples invariant lives in test_wizard_oracle.py (section 7);
this file pins the generator's shape: one firmware example per recipe-backed
firmware, needs drawn only from KNOWN_NEEDS, counts that match the wizard, and
deterministic output.
"""
from collections import Counter

import pytest

from esp_atlas_core.examples import GROUPS, RUN_FIRMWARE, generate_examples, read_examples
from esp_atlas_core.firmware import list_firmware, list_recipes, sort_by_popularity
from esp_atlas_core.wizard import KNOWN_NEEDS, wizard


@pytest.fixture(scope="module")
def catalog():
    """list_firmware() and list_recipes() read once for the module.

    get_firmware(id) and recipes_for_firmware(id) each re-parse every data file,
    so calling them per example made these tests do tens of thousands of parses.
    `firmware_by_id` answers get_firmware(id); `recipe_counts` answers
    len(recipes_for_firmware(id)), grouped by the same `firmware` field. Tests
    that monkeypatch list_firmware/list_recipes must not use this fixture.
    """
    firmware = list_firmware()
    return {
        "firmware": firmware,
        "firmware_by_id": {fw["id"]: fw for fw in firmware},
        "recipe_counts": Counter(r.get("firmware") for r in list_recipes()),
    }


def _by_kind(examples, kind):
    return [e for e in examples if e["kind"] == kind]


def test_firmware_examples_one_per_recipe_backed_firmware(built_db_path, catalog):
    examples = _by_kind(generate_examples(db_path=built_db_path), "firmware")
    recipe_counts = catalog["recipe_counts"]
    expected = {fw["id"]: fw for fw in catalog["firmware"] if recipe_counts[fw["id"]]}

    assert {e["firmware"] for e in examples} == set(expected)
    for e in examples:
        fw = expected[e["firmware"]]
        assert e["id"] == f"run-{fw['id']}"
        assert e["label"] == f"Run {fw['name']}"
        assert e["count"] == recipe_counts[fw["id"]]
        assert "needs" not in e


def test_firmware_examples_ordered_by_the_shared_popularity_comparator(built_db_path, catalog):
    """SPEC-firmware-popularity.md §3.B/§3.C: the home shelf must rank exactly
    like `/firmware?sort=popularity` -- both reuse esp_atlas_core.firmware.
    sort_by_popularity, so they can never diverge."""
    examples = _by_kind(generate_examples(db_path=built_db_path), "firmware")
    recipe_backed = {fw["id"] for fw in catalog["firmware"] if catalog["recipe_counts"][fw["id"]]}
    expected_order = [
        fw["id"] for fw in sort_by_popularity(catalog["firmware"]) if fw["id"] in recipe_backed
    ]
    assert [e["firmware"] for e in examples] == expected_order


def test_firmware_examples_carry_stars_and_forks_from_their_firmware(built_db_path, catalog):
    for e in _by_kind(generate_examples(db_path=built_db_path), "firmware"):
        fw = catalog["firmware_by_id"].get(e["firmware"])
        popularity = fw.get("popularity") or {}
        assert e.get("stars") == popularity.get("stars"), e["id"]
        assert e.get("forks") == popularity.get("forks"), e["id"]
        assert e.get("github_as_of") == popularity.get("github_as_of"), e["id"]
        assert e.get("as_of") == popularity.get("as_of"), e["id"]


def test_firmware_examples_omit_stars_and_forks_when_firmware_has_no_popularity(built_db_path, monkeypatch):
    fake_firmware = {
        "id": "fake-fw", "name": "Fake Firmware", "category": "multi", "capabilities": [],
    }
    fake_recipe = {"id": "fake-board__fake-fw", "board": "fake-board", "firmware": "fake-fw"}
    monkeypatch.setattr("esp_atlas_core.examples.list_firmware", lambda: [fake_firmware])
    monkeypatch.setattr("esp_atlas_core.examples.list_recipes", lambda: [fake_recipe])

    examples = _by_kind(generate_examples(db_path=built_db_path), "firmware")

    assert len(examples) == 1
    assert "stars" not in examples[0]
    assert "forks" not in examples[0]
    assert "github_as_of" not in examples[0]
    assert "as_of" not in examples[0]


def test_firmware_example_projects_metric_date_and_legacy_date_independently(built_db_path, monkeypatch):
    fake_firmware = {"id": "fake-fw", "name": "Fake Firmware", "category": "multi", "capabilities": [],
                     "popularity": {"stars": 7, "github_as_of": "2026-11-06T17:00:00Z",
                                    "downloads": 2000, "as_of": "2026-09-20"}}
    fake_recipe = {"id": "fake-board__fake-fw", "board": "fake-board", "firmware": "fake-fw"}
    monkeypatch.setattr("esp_atlas_core.examples.list_firmware", lambda: [fake_firmware])
    monkeypatch.setattr("esp_atlas_core.examples.list_recipes", lambda: [fake_recipe])

    example = _by_kind(generate_examples(db_path=built_db_path), "firmware")[0]
    assert example["github_as_of"] == "2026-11-06T17:00:00Z"
    assert example["as_of"] == "2026-09-20"


def test_needs_examples_use_only_known_needs(built_db_path):
    for e in _by_kind(generate_examples(db_path=built_db_path), "needs"):
        unknown = set(e["needs"]) - KNOWN_NEEDS
        assert not unknown, f"{e['id']} uses unknown need(s) {sorted(unknown)}"
        assert "firmware" not in e


def test_needs_examples_counts_equal_wizard_result_counts(built_db_path):
    for e in _by_kind(generate_examples(db_path=built_db_path), "needs"):
        assert e["count"] == len(wizard(e["needs"], db_path=built_db_path)), e["id"]


def test_example_ids_and_labels_are_unique_and_non_empty(built_db_path):
    examples = generate_examples(db_path=built_db_path)
    ids = [e["id"] for e in examples]
    labels = [e["label"] for e in examples]
    assert all(ids) and all(labels)
    assert len(set(ids)) == len(ids)
    assert len(set(labels)) == len(labels)


def test_every_example_carries_a_known_group(built_db_path):
    """The three home shelves (SPEC-home-explorer §2) are decided here, not in the client."""
    for e in generate_examples(db_path=built_db_path):
        assert e["group"] in GROUPS, f"{e['id']} has unknown group {e['group']!r}"
        if e["kind"] == "firmware":
            assert e["group"] == RUN_FIRMWARE


def test_generate_examples_is_deterministic(built_db_path):
    assert generate_examples(db_path=built_db_path) == generate_examples(db_path=built_db_path)


def test_firmware_examples_describe_themselves_from_real_fields(built_db_path, catalog):
    """The card's middle tier is derived, never editorial copy.

    Every firmware carries a `category`, so every firmware example must describe
    itself; and the description may only contain that category's label plus
    capabilities the record actually declares.
    """
    from esp_atlas_core.examples import _CATEGORY_LABELS

    for e in _by_kind(generate_examples(db_path=built_db_path), "firmware"):
        description = e.get("description")
        assert description, f"{e['id']} has no description"
        fw = catalog["firmware_by_id"].get(e["firmware"])
        assert description.startswith(_CATEGORY_LABELS.get(fw["category"], fw["category"]))
        for capability in description.split(" · ")[1].split(", ") if " · " in description else []:
            assert capability in fw["capabilities"], f"{e['id']}: invented capability {capability!r}"


def test_needs_examples_have_no_description(built_db_path):
    """Their query already says what they select for; a second tier would repeat it."""
    for e in _by_kind(generate_examples(db_path=built_db_path), "needs"):
        assert "description" not in e


def test_read_examples_matches_freshly_generated_examples(built_db_path):
    """index_build.build_index() precomputes generate_examples()'s own output
    (see esp_atlas_core.index_build); the fast read must be byte-identical to
    calling the generator itself, since both come from one source of truth."""
    assert read_examples(db_path=built_db_path) == generate_examples(db_path=built_db_path)


def test_read_examples_does_not_call_wizard_again(built_db_path, monkeypatch):
    """The whole point of precomputing at build time is that /examples never
    re-runs the per-candidate wizard() queries on the request path."""
    baseline = read_examples(db_path=built_db_path)

    def _boom(*args, **kwargs):
        raise AssertionError("read_examples() must read the precomputed cache, not call wizard() again")

    monkeypatch.setattr("esp_atlas_core.examples.wizard", _boom)
    assert read_examples(db_path=built_db_path) == baseline


def test_a_firmware_example_carries_its_name_and_only_a_cited_logo(built_db_path, monkeypatch):
    """site-360 leftovers S2b: the home card shows the firmware's own name and its mark; a logo without its
    `field: logo` source row never leaves the record (the card draws a monogram instead)."""
    logo = {"kind": "emoji", "emoji": "\U0001F988", "sha": "2b6ba4d" + "0" * 33}
    cited = {"id": "cited", "name": "Cited FW", "category": "multi", "capabilities": [], "logo": logo,
             "sources": [{"field": "logo", "url": "https://github.com/o/r/blob/x/README.md", "verified": "2026-11-30"}]}
    uncited = {"id": "uncited", "name": "Uncited FW", "category": "multi", "capabilities": [], "logo": logo,
               "sources": [{"field": "*", "url": "https://github.com/o/r", "verified": "2026-11-30"}]}
    recipes = [{"id": f"b__{f}", "board": "b", "firmware": f} for f in ("cited", "uncited")]
    monkeypatch.setattr("esp_atlas_core.examples.list_firmware", lambda: [cited, uncited])
    monkeypatch.setattr("esp_atlas_core.examples.list_recipes", lambda: recipes)
    by_id = {e["firmware"]: e for e in _by_kind(generate_examples(db_path=built_db_path), "firmware")}
    assert by_id["cited"]["name"] == "Cited FW" and by_id["cited"]["logo"] == logo
    assert by_id["uncited"]["name"] == "Uncited FW" and "logo" not in by_id["uncited"]
