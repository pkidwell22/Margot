# BROWSER-009: Skill Spec v2 and Loader

## Overview
Define a browser-specific skill schema and implement a loader/matcher that selects skills by task and URL.

## Priority
P1 - High

## Effort
~3 hours

## Dependencies
- BROWSER-001

---

## Decision (Locked)
Browser skills MUST reuse the existing Skills V2 framework in `margot-backend/skills`.  
Browser-specific fields live under a `browser:` namespace in frontmatter.  
No separate browser-only schema will be introduced.

## Requirements
1. Skill schema fields:
   - `name`, `version`, `triggers`, `domains`, `required_context`
   - `selectors`, `flows`, `success_rules`, `common_failures`
2. Align with the existing Skills V2 frontmatter used in `margot-backend/skills`.
   - Browser-specific fields must live under a namespaced `browser:` section.
   - If a field name differs, provide a mapping layer.
3. Implement a loader that returns:
   - matched skills
   - skill content or parsed JSON
4. Provide a matching strategy:
   - task keyword match
   - domain match
   - explicit user override

## Implementation Notes
1. Prefer YAML frontmatter or JSON for machine parsing.
2. Provide a default skill directory under `browser/skills/`.
3. Avoid introducing a parallel skill system without a compatibility layer.

## Success Criteria
1. Given a LinkedIn task, the loader returns the LinkedIn skill.
2. Given a Google Drive task, the loader returns the Drive skill.
