## Priority: P2 Medium
## Status: READY
## Estimated Effort: 45-60 minutes

**Blocked by**: #29
**Blocks**: None

---

## Problem Statement

After adding new frontmatter metadata, existing skills will not benefit until we backfill a few high-impact skills with `requires` and `install` data. This is needed to validate the schema and make the metadata immediately useful.

---

## Implementation

### 1) Audit High-Impact Skills

Start with skills that have obvious requirements:

- `firecrawl-web` (requires `FIRECRAWL_API_KEY`)
- `applescript-*` (macOS only; add `requires.os: ["darwin"]`)
- `ga4-reporting` (requires Google Cloud marketing connection; use `requires.connections: [marketing]`)
- `email-compose` (requires Google Cloud productivity connection; use `requires.connections: [productivity]`)

Do a quick scan of `skills/` to identify any other obvious requirements and adjust scope/estimate if needed.

### 2) Add Metadata Frontmatter

For each skill, add (where applicable):

- `homepage`
- `requires` (env/bins/os)
- `install` (if a CLI is optional)
- `requires.connections` when a specific connection type is necessary

Keep it minimal and accurate; avoid guessing.

---

## Verification

1) Run `python scripts/validate_skills.py`.
2) Call `GET /skills` and confirm metadata appears for the updated skills.

---

## Rollback

Revert the frontmatter changes in the updated SKILL.md files.

---

## Notes

- Only update skills with clear requirements to avoid stale metadata.
- This ticket validates the new schema before broad adoption.
