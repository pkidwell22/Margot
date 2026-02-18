"""Tests for generated skill registry canonicalization helpers."""

from app.services import skill_registry


def test_generated_canonical_coerces_invalid_types(monkeypatch):
    """Invalid registry metadata types coerce to canonical defaults."""

    monkeypatch.setattr(
        skill_registry,
        "_load_registry",
        lambda: {
            "skills": {
                "bad-meta": {
                    "description": None,
                    "source_path": {"bad": "path"},
                    "agent_types": "browser",
                    "allowed_tools": None,
                    "tags": "taggy",
                    "domains": 123,
                    "url_patterns": {"x": 1},
                    "max_context_tokens": "oops",
                }
            }
        },
    )

    entries = skill_registry.list_generated_canonical_skills()

    assert len(entries) == 1
    entry = entries[0]
    assert entry["name"] == "bad-meta"
    assert entry["description"] == "Generated skill: bad-meta"
    assert entry["source_path"] == ""
    assert entry["agent_types"] == []
    assert entry["allowed_tools"] == []
    assert entry["tags"] == []
    assert entry["domains"] == []
    assert entry["url_patterns"] == []
    assert entry["max_context_tokens"] == 0


def test_generated_canonical_parses_numeric_token_strings(monkeypatch):
    """Numeric max_context_tokens strings are parsed as integers."""

    monkeypatch.setattr(
        skill_registry,
        "_load_registry",
        lambda: {
            "skills": {
                "good-meta": {
                    "description": "Good",
                    "source_path": "generated/good-meta",
                    "agent_types": ["browser"],
                    "allowed_tools": ["browser_click"],
                    "tags": ["jobs"],
                    "domains": ["linkedin.com"],
                    "url_patterns": ["/jobs/**"],
                    "max_context_tokens": "1500",
                }
            }
        },
    )

    entries = skill_registry.list_generated_canonical_skills()

    assert len(entries) == 1
    entry = entries[0]
    assert entry["source_path"] == "generated/good-meta"
    assert entry["agent_types"] == ["browser"]
    assert entry["max_context_tokens"] == 1500
