# Ticket 00: SKILL.md Template Specification

## Summary
Define the standard SKILL.md format with YAML frontmatter for the unified skills framework.

## Priority
**P0 - Specification**

## Effort
~30 minutes (spec only, no code)

---

## SKILL.md Format

### YAML Frontmatter

All SKILL.md files begin with YAML frontmatter delimited by `---`:

```yaml
---
# REQUIRED
name: linkedin-jobs
description: Search and browse job listings on LinkedIn

# ROUTING/MATCHING (all optional)
agent_types:              # Which agents can use this skill
  - browser
  - coordinator
triggers:                 # Task phrases that activate this skill
  - "search for jobs"
  - "find jobs"
  - "browse jobs"
domains:                  # Domains where skill applies
  - linkedin.com
  - www.linkedin.com
url_patterns:             # URL path patterns (glob syntax)
  - "/jobs/*"
  - "/jobs/search/**"
tags:                     # Categorization tags (kebab-case)
  - job-search
  - automation

# EXECUTION (all optional)
allowed_tools:            # Tools this skill can use
  - browser_click
  - browser_type
  - browser_scroll
required_context:         # Context keys needed
  - user.email
  - user.resume_url
max_context_tokens: 1500  # Token limit for this skill's content
success_criteria: |       # How to determine success
  Job search results are displayed and user can browse listings.
---

# Skill Content Here

The markdown body contains the actual skill instructions...
```

### Field Reference

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `name` | ✓ | string | Unique skill identifier (kebab-case) |
| `description` | ✓ | string | Brief description for listing/matching |
| `agent_types` | | list[string] | Agents that can use this skill |
| `triggers` | | list[string] | Task phrases that activate skill |
| `domains` | | list[string] | Applicable domain names |
| `url_patterns` | | list[string] | URL path glob patterns |
| `tags` | | list[string] | Categorization tags |
| `allowed_tools` | | list[string] | Allowed tool names |
| `required_context` | | list[string] | Required context keys |
| `max_context_tokens` | | int | Max tokens (default: 1500) |
| `success_criteria` | | string | Success definition |

### Key Format Notes

**Both snake_case and kebab-case are accepted and normalized:**
- `allowed_tools` ✓ (preferred)
- `allowed-tools` ✓ (legacy, auto-normalized)

### Supported Glob Syntax

| Pattern | Matches | Example |
|---------|---------|---------|
| `*` | Any characters except `/` | `/jobs/*` matches `/jobs/123` but not `/jobs/a/b` |
| `**` | Any characters including `/` | `/jobs/**` matches `/jobs/a/b/c` |
| `?` | Single character | `/job?` matches `/jobs` or `/joba` |

> **Note:** Character classes `[abc]` are NOT supported to keep matching simple.
> Use multiple patterns if you need to match alternatives.

### Pattern Examples

```yaml
url_patterns:
  # Single segment wildcard
  - "/jobs/*"           # /jobs/123, /jobs/abc
  
  # Multi-segment wildcard
  - "/jobs/**"          # /jobs/a/b/c, /jobs/view/123/details
  
  # Specific path with wildcard
  - "/in/*/jobs"        # /in/google/jobs, /in/microsoft/jobs
  
  # Query parameters (if needed)
  - "/search?*"         # /search?q=test
```

### Agent Types

Valid values for `agent_types`:

| Value | Description |
|-------|-------------|
| `browser` | Browser automation agent |
| `coordinator` | Main orchestration agent |
| `desktop` | Desktop automation (AppleScript) |
| `research` | Deep research agent |

Skills with no `agent_types` are available to all agents.

---

## Complete Example

```yaml
---
name: linkedin-apply
description: Apply to jobs on LinkedIn using Easy Apply

agent_types:
  - browser

triggers:
  - "apply to jobs"
  - "easy apply"
  - "submit application"
  - "apply on linkedin"

domains:
  - linkedin.com

url_patterns:
  - "/jobs/*"
  - "/jobs/view/*"
  - "/jobs/collections/*"

tags:
  - job-search
  - automation
  - linkedin

allowed_tools:
  - browser_click
  - browser_type
  - browser_scroll
  - browser_wait

required_context:
  - user.email
  - user.phone
  - user.resume_url

max_context_tokens: 2000

success_criteria: |
  Application is successfully submitted OR
  application is saved for later review.
---

# LinkedIn Easy Apply

## Overview
This skill automates the LinkedIn Easy Apply process.

## Steps
1. Navigate to job listing
2. Click "Easy Apply" button
3. Fill in required fields
4. Submit application

## Error Handling
- If phone number is required but not provided, ask user
- If resume upload fails, try text paste fallback
```

## Acceptance Criteria

- [ ] Spec document covers all frontmatter fields
- [ ] Both snake_case and kebab-case are documented as valid
- [ ] Glob syntax is clearly documented (no [abc] support)
- [ ] Agent types are enumerated
- [ ] Complete example provided
- [ ] URL pattern examples show * vs ** behavior

## Dependencies
None (specification only)

## Blocks
- Ticket 02 (SkillsManager extension)
- Ticket 08 (Validation script)
