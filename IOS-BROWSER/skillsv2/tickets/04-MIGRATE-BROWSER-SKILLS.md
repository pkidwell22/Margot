# Ticket 04: Migrate Browser Skills to Global Skills

## Summary
Create the canonical skills directory and migrate existing browser-specific skills to the new SKILL.md format.

## Priority
**P1 - Required for Integration**

## Effort
~2 hours

## Files to Create

### Directory Structure

```
margot-backend/skills/
├── linkedin-jobs/
│   └── SKILL.md
├── linkedin-apply/
│   └── SKILL.md
└── README.md
```

### `margot-backend/skills/README.md`

```markdown
# Margot Skills

This directory contains skill definitions for Margot's unified skills framework.

## Structure

Each skill lives in its own directory with a `SKILL.md` file:

```
skills/
├── {skill-name}/
│   ├── SKILL.md        # Required: Skill definition
│   ├── scripts/        # Optional: Executable scripts
│   └── references/     # Optional: Reference documents
```

## SKILL.md Format

See `IOS-BROWSER/Browser/tickets/00-SKILL-TEMPLATE-SPEC.md` for the full specification.

## Adding a New Skill

1. Create directory: `skills/{skill-name}/`
2. Create `SKILL.md` with YAML frontmatter
3. Run validation: `python scripts/validate_skills.py`
4. Test with debug endpoint: `POST /api/skills/debug-select`
```

### `margot-backend/skills/linkedin-jobs/SKILL.md`

```yaml
---
name: linkedin-jobs
description: Navigate and search LinkedIn job listings with filters
agent_types:
  - browser
triggers:
  - "search for jobs"
  - "find jobs"
  - "look for jobs"
  - "job search"
  - "browse jobs"
  - "linkedin jobs"
domains:
  - linkedin.com
  - www.linkedin.com
url_patterns:
  - "/jobs/*"
  - "/jobs/search/*"
allowed_tools:
  - browser_click
  - browser_type
  - browser_scroll
  - browser_wait
  - browser_screenshot
  - browser_navigate
max_context_tokens: 1200
tags:
  - job-search
  - navigation
  - linkedin
success_criteria: "Job listings are visible and match search criteria"
---

## Overview

This skill handles navigation and searching of LinkedIn job listings. Use this for finding jobs, not for applying (see linkedin-apply for applications).

## Prerequisites

- User must be logged into LinkedIn
- User should provide search criteria (job title, location, etc.)

## Workflow

### 1. Navigate to Jobs Section

If not already on LinkedIn Jobs:
1. Click "Jobs" in the main navigation bar
2. Wait for jobs page to load

### 2. Enter Search Criteria

1. Locate the search input field (placeholder: "Search by title, skill, or company")
2. Clear any existing text
3. Enter the job title or keywords
4. Locate the location input field
5. Clear existing location if needed
6. Enter the desired location
7. Press Enter or click the search button

### 3. Apply Filters (Optional)

Common filters to apply based on user preferences:
- **Date Posted**: Click dropdown, select timeframe (Past 24 hours, Past week, etc.)
- **Experience Level**: Entry, Associate, Mid-Senior, Director, Executive
- **Job Type**: Full-time, Part-time, Contract, Internship
- **Remote**: On-site, Remote, Hybrid
- **Easy Apply**: Toggle to show only Easy Apply jobs

### 4. Browse Results

1. Scroll through job listings
2. Click on job cards to view details
3. Job details appear in the right panel

## UI Element Reference

| Element | Selector Hint | Notes |
|---------|---------------|-------|
| Jobs nav link | `a[href*="/jobs"]` or text "Jobs" | Main navigation |
| Search input | `input[aria-label*="Search"]` | Job title/keywords |
| Location input | `input[aria-label*="Location"]` | City, state, or "Remote" |
| Search button | Button near search inputs | May be icon or text |
| Filter dropdowns | Various, look for filter labels | Click to expand options |
| Job cards | List items in results | Click to view details |

## Error Handling

| Situation | Action |
|-----------|--------|
| No results found | Suggest broadening search criteria |
| Page doesn't load | Refresh and retry once |
| Login required | Inform user they need to log in |
| Filter not found | Skip filter, continue with available options |
```

### `margot-backend/skills/linkedin-apply/SKILL.md`

```yaml
---
name: linkedin-apply
description: Automates Easy Apply flow on LinkedIn job listings
agent_types:
  - browser
triggers:
  - "apply to jobs"
  - "easy apply"
  - "submit application"
  - "apply for position"
  - "apply for job"
  - "submit my application"
domains:
  - linkedin.com
  - www.linkedin.com
url_patterns:
  - "/jobs/*"
  - "/jobs/view/*"
  - "/jobs/search/*"
allowed_tools:
  - browser_click
  - browser_type
  - browser_scroll
  - browser_wait
  - browser_screenshot
max_context_tokens: 1500
tags:
  - job-search
  - automation
  - forms
  - application
success_criteria: "Application submitted confirmation visible or 'Applied' badge appears on job listing"
---

## Overview

This skill handles the LinkedIn Easy Apply workflow for job applications. Only use for jobs with the "Easy Apply" button—external applications require a different approach.

## Prerequisites

- User must be logged into LinkedIn
- Job listing must have "Easy Apply" button (blue button, not just "Apply")
- User should have a default resume set in LinkedIn

## Identifying Easy Apply Jobs

**Easy Apply**: Blue button that says "Easy Apply" - handled by this skill
**Apply**: Gray or different-colored button - external application, not this skill

## Workflow

### 1. Click Easy Apply Button

1. Locate the "Easy Apply" button on the job listing
2. Click to open the application modal
3. Wait for modal to fully load

### 2. Handle Contact Information

The first step usually shows contact info:
1. Verify email and phone are correct (usually pre-filled)
2. If missing, fill in from user's profile
3. Click "Next" to continue

### 3. Handle Resume Selection

Resume step options:
1. **Default resume shown**: Click "Next" to use it
2. **Multiple resumes**: Select the most relevant one
3. **Upload option**: Only use if user specifically requests

### 4. Handle Additional Questions

Common question types:

**Years of Experience**
- Look for numeric input
- Enter honest number based on user's background

**Work Authorization**
- "Are you authorized to work in [country]?"
- Answer based on user's actual status

**Sponsorship**
- "Will you now or in the future require sponsorship?"
- Answer honestly (usually "No" unless user specifies)

**Cover Letter**
- If required, check if user has provided one
- If optional, skip unless user requests

**Custom Questions**
- Read carefully, answer based on available context
- For ambiguous questions, make reasonable assumptions

### 5. Review and Submit

1. Review page shows summary of application
2. Verify all information is correct
3. Click "Submit application"
4. Wait for confirmation modal

### 6. Confirm Submission

Look for:
- "Application submitted" message
- Green checkmark or success indicator
- "Applied" badge on the job listing

## Multi-Page Form Navigation

The modal uses pagination. Handle gracefully:
1. Look for "Next" button to advance
2. Look for progress indicator (e.g., "Step 2 of 4")
3. "Review" button appears on final input step
4. "Submit" button on review step

## Error Handling

| Error | Action |
|-------|--------|
| "Easy Apply" not visible | Check if external application; inform user |
| Modal doesn't open | Scroll job into view, retry click |
| Required field error | Read error message, fill field, retry |
| "Already applied" message | Inform user, skip to next job |
| Network error on submit | Wait 3 seconds, retry once |
| Unexpected question type | Take screenshot, ask user for guidance |

## Important Notes

- **Never apply to jobs the user hasn't approved**
- **Stop and ask if any question is unclear**
- **Take screenshot on any error for debugging**
- **Respect daily application limits set by user**
```

## Files to Modify

### Update `margot-backend/app/services/skills_manager.py`

Add the new skills directory to the search paths:

```python
SKILLS_DIRECTORIES = [
    Path(__file__).parent.parent.parent / "skills",  # margot-backend/skills/
    # ... existing paths
]
```

### Deprecate Browser Registry

In `margot-backend/app/services/browser_control/skills/registry.py`:

```python
"""
DEPRECATED: This registry is being replaced by the global SkillsManager.

During the transition period (ENABLE_SKILLS_V2=False), this registry
is still used. Once ENABLE_SKILLS_V2=True, this file can be removed.

See: margot-backend/skills/ for the new skill definitions.
"""

import warnings
from app.core.config import settings

def get_skill(name: str) -> Optional[str]:
    if settings.ENABLE_SKILLS_V2:
        warnings.warn(
            "browser_control.skills.registry is deprecated. "
            "Use app.services.skills_manager.SkillsManager instead.",
            DeprecationWarning,
            stacklevel=2
        )
        # Delegate to new system
        from app.services.skills_manager import SkillsManager
        manager = SkillsManager()
        skill = manager.get_skill(name)
        return skill.get("content") if skill else None
    
    # Legacy behavior
    return _legacy_get_skill(name)
```

## Acceptance Criteria

- [ ] `margot-backend/skills/` directory created
- [ ] `linkedin-jobs/SKILL.md` created with full content
- [ ] `linkedin-apply/SKILL.md` created with full content
- [ ] `README.md` added to skills directory
- [ ] SkillsManager finds skills in new directory
- [ ] Browser registry shim delegates when feature flag is on
- [ ] Old skill content preserved (can diff to verify)

## Testing

```python
# Verify skills are discoverable
from app.services.skills_manager import SkillsManager

manager = SkillsManager()

# Check linkedin-jobs
jobs_skill = manager.get_skill("linkedin-jobs")
assert jobs_skill is not None
assert "linkedin.com" in jobs_skill["domains"]
assert "browser" in jobs_skill["agent_types"]

# Check linkedin-apply
apply_skill = manager.get_skill("linkedin-apply")
assert apply_skill is not None
assert "apply to jobs" in apply_skill["triggers"]
assert "Easy Apply" in apply_skill["content"]

# Verify agent type filtering
browser_skills = manager.list_skills_for_agent("browser")
assert any(s.name == "linkedin-jobs" for s in browser_skills)
assert any(s.name == "linkedin-apply" for s in browser_skills)
```

## Migration Validation

Run diff to ensure content preservation:

```bash
# Compare old vs new content (structure will differ, but core content should match)
diff margot-backend/app/services/browser_control/skills/linkedin_jobs.md \
     margot-backend/skills/linkedin-jobs/SKILL.md
```

## Dependencies
- Ticket 02 (SkillsManager path updates)

## Blocked By
- Ticket 02

## Blocks
- Ticket 05 (Browser Agent needs skills to exist)
