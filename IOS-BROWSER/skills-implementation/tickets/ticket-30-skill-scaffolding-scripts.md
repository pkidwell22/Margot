## Priority: P2 Medium
## Status: READY
## Estimated Effort: 60-90 minutes

**Blocked by**: #29
**Blocks**: None

---

## Problem Statement

Skill creation is manual and inconsistent. We need a simple scaffolding flow so new skills are created with the correct structure and frontmatter, and optional resources are easy to add.

---

## Implementation

### 1) Add an Init Script

**File:**
- `margot-backend/scripts/init_skill.py`

Script behavior:
- Create `skills/<skill-name>/` with `SKILL.md`
- Optional `scripts/`, `references/`, `assets/` directories via flags
- Use a template frontmatter including the new metadata fields
- If the target directory already exists, **fail by default** with a clear error. Add `--force` to overwrite.

Template location:
- `margot-backend/scripts/templates/skill/SKILL.md` (editable without touching the script)
- Create the template directory and file as part of this ticket

CLI shape:

```bash
python scripts/init_skill.py <skill-name> --path margot-backend/skills \
  --resources scripts,references,assets
```

Default skills path:
- If `--path` is not provided, default to `settings.skills_dir` when available, else `margot-backend/skills`.

### 2) Add a Packaging Script (Optional)

**File:**
- `margot-backend/scripts/package_skill.py`

Create a `.skill` zip from a skill directory for sharing or backup.

Format:
- Zip of the skill directory preserving structure (SKILL.md + scripts/references/assets).
- No manifest required; follows Anthropic skill directory convention.

```bash
python scripts/package_skill.py margot-backend/skills/my-skill --out dist
```

### 3) Update Skill Authoring Docs

**File:**
- `margot-backend/skills/README.md`

Add a short section covering the new script(s) and recommended workflow.

Validation hook:
- After init, run `python scripts/validate_skills.py --skills-dir <path>` by default.
- Allow `--no-validate` to skip.

---

## Verification

1) Run `init_skill.py` to create a new skill.
2) Confirm `SKILL.md` contains valid frontmatter.
3) Validate with `python scripts/validate_skills.py`.
4) (If added) Run `package_skill.py` and confirm the `.skill` file contains SKILL.md and any resources.

---

## Rollback

Remove the new scripts and README updates.

---

## Notes

- Keep template SKILL.md lean; move long content into `references/`.
