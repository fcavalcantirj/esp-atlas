"""The parse cache (esp_atlas_core.frontmatter._BY_TEXT): an unchanged file is parsed once, a changed file is
always re-parsed, and no caller can change what the next caller reads."""
from esp_atlas_core import frontmatter


def test_unchanged_text_is_parsed_once_and_a_change_is_always_seen(tmp_path, monkeypatch):
    monkeypatch.delenv("ESP_ATLAS_IMMUTABLE_DATA", raising=False)
    calls = []
    real = frontmatter.parse_frontmatter_text
    monkeypatch.setattr(frontmatter, "parse_frontmatter_text", lambda t: calls.append(1) or real(t))
    f = tmp_path / "x.md"
    f.write_text("---\nid: a\ntags: [one]\n---\nbody\n", encoding="utf-8")
    assert frontmatter.parse_frontmatter(f)[0] == {"id": "a", "tags": ["one"]}
    assert frontmatter.parse_frontmatter(f)[0] == {"id": "a", "tags": ["one"]}
    assert len(calls) == 1
    f.write_text("---\nid: b\ntags: [one]\n---\nbody\n", encoding="utf-8")   # same size, new content
    assert frontmatter.parse_frontmatter(f)[0]["id"] == "b"
    assert len(calls) == 2


def test_a_caller_mutating_its_copy_never_changes_the_next_read(tmp_path, monkeypatch):
    monkeypatch.delenv("ESP_ATLAS_IMMUTABLE_DATA", raising=False)
    f = tmp_path / "y.md"
    f.write_text("---\nid: y\ntags: [one]\n---\n", encoding="utf-8")
    first, _ = frontmatter.parse_frontmatter(f)
    first["tags"].append("two")
    first["id"] = "changed"
    assert frontmatter.parse_frontmatter(f)[0] == {"id": "y", "tags": ["one"]}
