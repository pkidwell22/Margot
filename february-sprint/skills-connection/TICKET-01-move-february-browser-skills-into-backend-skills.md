# TICKET-01: Move February Browser Skills into Backend `skills/`

**Priority**: High  
**Effort**: 60 minutes  
**Risk**: Medium (content move with path changes)  
**Status**: Ready for Implementation

---

## Overview

Move all browser skill folders from `margot/february-sprint/browser-skills/` into `margot-backend/skills/` so backend runtime discovery uses one canonical location.

---

## Problem

- February browser skills currently live outside backend canonical `skills/`.
- Runtime discovery is configured around backend skill directory semantics.
- Keeping two long-term skill roots increases drift and deployment mistakes.

---

## Required Changes

1. Move all 31 folders from:
   - `margot/february-sprint/browser-skills/`
   into:
   - `margot-backend/skills/`
2. Preserve each folder name and `SKILL.md` content exactly unless validation requires fixes.
3. Run SkillsManager discovery validation against backend `skills/` after move.
4. Resolve any name/path collisions explicitly (none expected, still enforce check in implementation).
5. After successful validation, remove moved folders from sprint source directory.
6. Add a short migration note in this sprint folder describing where skills now live.

---

## Exact Implementation Steps (Do Not Improvise)

1. Pre-check destination collisions in `margot-backend/skills/` against the 31 folder names.
2. Move folders (preserve directory names exactly).
3. Validate with `SkillsManager('skills').discover_skills(validate=True)` from backend root.
4. Confirm all 31 moved folders are discoverable in backend location.
5. Confirm source directory no longer contains moved folders.
6. Write migration note file:
   - `margot/february-sprint/skills-connection/MIGRATION-NOTE-browser-skills-location.md`

---

## Suggested Command Sequence

```bash
# 1) Verify destination and source state
cd /Users/user/Projects/Margot/margot
ls margot-backend/skills
ls february-sprint/browser-skills

# 2) Move folders (single operation)
mv february-sprint/browser-skills/* margot-backend/skills/

# 3) Validate discovery from backend root
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/python -c "from app.services.skills_manager import SkillsManager; m=SkillsManager('skills'); s=m.discover_skills(validate=True); print('skills:', len(s)); print('has job-boards:', 'job-boards' in s)"
```

If any folder fails validation, fix only that folder's `SKILL.md` metadata and rerun validation.

---

## Expected Skill Folders (31)

`accessibility-tree-navigation`, `anti-bot-stealth`, `authentication-login`, `calendar-scheduling`, `captcha-detection`, `clipboard-operations`, `cookie-consent`, `data-extraction`, `drag-and-drop`, `email-webmail`, `error-recovery`, `file-upload-download`, `form-filling`, `github-web`, `google-search`, `google-workspace`, `job-boards`, `modal-dialog`, `multi-tab-management`, `navigation-tabs`, `network-monitoring`, `pagination-scroll`, `pdf-generation`, `responsive-viewport`, `screenshot-verification`, `search-filter`, `shopping-ecommerce`, `social-media`, `state-persistence`, `travel-booking`, `wait-strategies`

---

## Acceptance Criteria

- [ ] All 31 folders exist in `margot-backend/skills/`.
- [ ] SkillsManager validation passes for moved skills.
- [ ] No skill naming collisions are introduced.
- [ ] Sprint source directory no longer contains moved skill folders.
- [ ] Migration note points contributors to backend canonical location.
- [ ] At least one moved sample skill (for example `job-boards`) appears in validation output.

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/python -c "from app.services.skills_manager import SkillsManager; m=SkillsManager('skills'); s=m.discover_skills(validate=True); print('skills:', len(s))"
```

---

## Out of Scope

- Runtime flag activation (`enable_skills_v2`) changes.
- Browser agent selection/injection logic updates.

---

## Coding-Agent Tripwires

1. Do not copy-and-leave duplicates; this ticket is a **move** to canonical backend location.
2. Do not rename skill directories during move; frontmatter `name` must continue matching directory name.
3. Do not modify unrelated backend skills while resolving moved-skill issues.
4. Do not skip validation before declaring completion.
