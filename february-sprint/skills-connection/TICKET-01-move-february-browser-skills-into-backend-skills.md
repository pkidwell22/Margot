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

## Expected Skill Folders (31)

`accessibility-tree-navigation`, `anti-bot-stealth`, `authentication-login`, `calendar-scheduling`, `captcha-detection`, `clipboard-operations`, `cookie-consent`, `data-extraction`, `drag-and-drop`, `email-webmail`, `error-recovery`, `file-upload-download`, `form-filling`, `github-web`, `google-search`, `google-workspace`, `job-boards`, `modal-dialog`, `multi-tab-management`, `navigation-tabs`, `network-monitoring`, `pagination-scroll`, `pdf-generation`, `responsive-viewport`, `screenshot-verification`, `search-filter`, `shopping-ecommerce`, `social-media`, `state-persistence`, `travel-booking`, `wait-strategies`

---

## Acceptance Criteria

- [ ] All 31 folders exist in `margot-backend/skills/`.
- [ ] SkillsManager validation passes for moved skills.
- [ ] No skill naming collisions are introduced.
- [ ] Sprint source directory no longer contains moved skill folders.
- [ ] Migration note points contributors to backend canonical location.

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
