# Margot Skills

This directory contains agent skills following the [Anthropic Skills specification](https://github.com/anthropics/skills).

## Structure

Each skill is a directory containing:
- `SKILL.md` - Main skill file with YAML frontmatter and markdown content
- `scripts/` - Optional directory for helper scripts
- `references/` - Optional directory for reference documents

## Creating a New Skill

Recommended: use the scaffolding script and template.

```bash
python scripts/init_skill.py my-skill --resources scripts,references,assets
```

- Template source: `margot-backend/scripts/templates/skill/SKILL.md`
- Defaults to `settings.skills_dir` when available, otherwise `margot-backend/skills`
- Fails if the skill directory exists unless `--force` is provided
- Runs validation by default; use `--no-validate` to skip

Optional: package a skill for sharing/backups.

```bash
python scripts/package_skill.py skills/my-skill --out dist
```

Manual option:

1. Create a directory with a lowercase, hyphen-case name (e.g., `my-skill`)
2. Create `SKILL.md` with the following frontmatter:

```yaml
---
name: my-skill
description: Brief description of what this skill does
homepage: https://docs.example.com
primary_env: FIRECRAWL_API_KEY
requires:
  env:
    - FIRECRAWL_API_KEY
  bins:
    - firecrawl
  connections:
    - marketing
install:
  - id: firecrawl-cli
    kind: node
    package: firecrawl-cli
    bins:
      - firecrawl
agent_types: [browser, coordinator]  # Which agents can use this skill
triggers:                             # Phrases that activate this skill
  - trigger phrase one
  - trigger phrase two
domains:                              # Websites this skill is for
  - example.com
url_patterns:                         # URL paths this skill handles
  - /path/*
  - /other/path/**
allowed_tools:                        # Tools this skill can use
  - browser_click
  - browser_type
tags:                                 # Searchable tags
  - category-tag
  - feature-tag
max_context_tokens: 1500              # Token limit for skill content
success_criteria: How to know the skill succeeded
---

# Skill: My Skill Name

## Overview
Description of the skill...

## Instructions
Step-by-step instructions...
```

## Frontmatter Fields

### Required
- `name` - Skill identifier (must match directory name)
- `description` - Brief description (max 1024 chars)

### Optional
- `agent_types` - List of agent types: `browser`, `coordinator`, `desktop`, `research`
- `triggers` - Phrases that trigger skill selection
- `domains` - Website domains the skill applies to
- `url_patterns` - URL path patterns (glob syntax: `*`, `**`, `?`)
- `allowed_tools` - List of allowed tool names
- `tags` - Searchable tags
- `max_context_tokens` - Maximum tokens for content (default: 1500)
- `success_criteria` - How to determine successful execution
- `license` - License identifier
- `metadata` - Additional key-value pairs
- `homepage` - Public reference link for the skill
- `primary_env` - Primary environment variable (single string)
- `requires` - Prerequisites (bins, any_bins, env, config, os, connections)
- `install` - Installation hints (list of install steps)
- `force_inject` - Always inject when score > 0
- `available_only` - Never auto-inject; only load via read_skill

## Requirements Metadata

- `requires.bins` = all binaries required
- `requires.any_bins` = at least one binary required
- `requires.connections` = required connection types (`marketing`, `productivity`, `custom`)

## Skill Selection

Skills are selected based on weighted scoring:

| Match Type | Weight |
|------------|--------|
| Exact trigger phrase | 100 |
| Partial trigger (60%+ words) | 40 |
| Domain match | 80 |
| URL pattern match | 60 |
| Tag word match | 20 |

Skills are selected up to a token budget (default 2000 tokens), prioritizing highest-scoring skills.

## Available Skills

| Skill | Description | Agent Types |
|-------|-------------|-------------|
| linkedin-jobs | Navigate and search LinkedIn job listings | browser |
| linkedin-apply | Complete LinkedIn Easy Apply workflows | browser |

## Validation

Run the validation script to check all skills:

```bash
python scripts/validate_skills.py
```

This validates:
- YAML frontmatter syntax
- Required fields present
- Name format (kebab-case)
- Agent types are valid
- URL patterns start with `/`
- Token limits are reasonable
