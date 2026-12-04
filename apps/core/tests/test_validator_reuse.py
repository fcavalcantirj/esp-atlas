"""validate_frontmatter reuses one checked validator per schema text: the same errors jsonschema.validate() reports,
and an edited schema file is used at once."""
import json
import shutil

import jsonschema

from esp_atlas_core import validate as v

BROKEN = [
    {"id": "x", "type": "board", "name": 5},
    {"id": "x"},
    {"id": "x", "type": "board", "brand": "m5stack", "name": "X", "soc": 12},
    "not a mapping",
]


def test_errors_match_jsonschema_validate():
    schema = v._load_schema("board")
    for fm in BROKEN[:3]:
        try:
            jsonschema.validate(fm, schema)
            expected = None
        except jsonschema.ValidationError as e:
            expected = e.message
        got = v.validate_frontmatter(fm, "board")["errors"]
        assert (got[0] if got else None) == expected


def test_an_edited_schema_file_is_used_at_once(tmp_path, monkeypatch):
    shutil.copytree(v.SCHEMA_DIR, tmp_path / "schema")
    monkeypatch.setattr(v, "SCHEMA_DIR", tmp_path / "schema")
    path = tmp_path / "schema" / v.SCHEMA_FILES["brand"]
    from esp_atlas_core.frontmatter import parse_frontmatter
    fm = parse_frontmatter(v.DATA_DIR / "brands" / "m5stack" / "brand.md")[0]
    before = v.validate_frontmatter(fm, "brand", ids={})
    schema = json.loads(path.read_text())
    schema.setdefault("required", []).append("zzz_new_field")
    path.write_text(json.dumps(schema))
    after = v.validate_frontmatter(fm, "brand", ids={})
    assert "'zzz_new_field' is a required property" in after["errors"]
    assert "'zzz_new_field' is a required property" not in before["errors"]
