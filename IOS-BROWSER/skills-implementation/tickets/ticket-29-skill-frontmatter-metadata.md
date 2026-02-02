## Priority: P1 High
## Status: READY
## Estimated Effort: 90-120 minutes

**Blocked by**: None
**Blocks**: #30, #31

---

## Problem Statement

Margot skills only support a small set of frontmatter fields today. We want skills to be self-describing with **required bins/env** and **install hints** so authors can see prerequisites immediately. Right now, those fields are rejected by validation and are not exposed in the skills API.

---

## Implementation

### 1) Extend Skill Frontmatter Schema

**Files:**
- `margot-backend/app/services/skills_manager.py`
- `margot-backend/scripts/validate_skills.py`

Add these optional fields to allowed frontmatter:

- `homepage` (string)
- `primary_env` (string)
- `requires` (mapping)
  - `bins` (list of strings)
  - `any_bins` (list of strings)
  - `env` (list of strings)
  - `config` (list of strings)
  - `os` (list of strings)
  - `connections` (list of strings)
- `install` (list of mappings)
  - `id` (string)
  - `kind` (enum: brew | node | go | uv | download)
  - `label` (string)
  - `bins` (list of strings)
  - `os` (list of strings)
  - `formula` (string)
  - `package` (string)
  - `module` (string)
  - `url` (string)
  - `archive` (string; archive filename or selector when URL contains multiple archives)
  - `extract` (bool)
  - `strip_components` (int)
  - `target_dir` (string)

Parsing/validation can be shallow (type checks only); no runtime use yet.

**Semantics:**
- `requires.bins` = all binaries required
- `requires.any_bins` = at least one binary required
- `requires.connections` = required connection types. Use **existing connection_type values** from the codebase (e.g., `marketing`, `productivity`, `custom`). Avoid `google_cloud_*` prefixes.
  - Source of truth: `margot-backend/app/mcp/google_cloud_client.py` (connection_type values)

**Unknown fields:**
- Validation should fail with a clear error message for unrecognized frontmatter keys.
- Forward-compatibility relies on the `metadata` blob for extra vendor-specific fields.

**Nested YAML errors:**
- If `requires` or `install` are the wrong type (e.g., string vs mapping/list), raise a validation error with the exact path (e.g., `requires must be a mapping`, `install must be a list of mappings`).

**Validation scope:**
- Update `validate_skills.py` to allow existing flags (`force_inject`, `available_only`) in addition to the new fields.

### 2) Persist in SkillMetadata

**Files:**
- `margot-backend/app/services/skills_manager.py`

Add fields to `SkillMetadata` and parse the new fields into that dataclass.

### 3) Expose via Skills API

**Files:**
- `margot-backend/app/routers/skills.py`
- `margot-backend/app/services/skills_manager.py` (list/detail helpers)

Include the new fields in:
- `SkillSummary`
- `SkillDetail` (decide to expose **full frontmatter** consistently: agent_types, triggers, tags, etc.)
- `list_skills()` and `get_skill_with_content()` payloads

### 4) Update Skill Authoring Docs

**Files:**
- `margot-backend/skills/README.md`

Document the new fields with a short example.

---

## Verification

1) Add a sample skill frontmatter with `requires` and `install`.
2) Run `python scripts/validate_skills.py`.
3) Call `GET /skills` and confirm fields appear in the response.

---

## Rollback

Remove the new fields from SkillMetadata, ALLOWED_FIELDS, and validation. Remove fields from API responses and README.

---

## Notes

- This is metadata only; no runtime behavior changes.
- Schema mirrors OpenClaw for portability.
