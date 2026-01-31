# Ticket 21: AppleScript Finder & File Operations Skills

## Priority: P1 High
## Status: READY
## Estimated Effort: 90-120 minutes

---

## Problem Statement

We need AppleScript skills for Finder and filesystem tasks so the coordinator can create, move, rename, copy, delete, and inspect files/folders using AppleScript.

---

## Implementation

Create the following skills under `margot-backend/skills/`:

### 1) `applescript-finder-file-ops/SKILL.md`

**Scope:**
- Create folder
- Rename file/folder
- Move file/folder
- Copy file
- Delete file (move to Trash)
- Empty Trash (destructive)

**Required frontmatter:**
- `agent_types: [coordinator]`
- `allowed-tools: [run_applescript]`
- `max_context_tokens: 1200`
- `tags: [applescript, finder, filesystem]`

**Safety:**
- Require explicit user confirmation for:
  - delete operations
  - empty trash
  - “with replacing” overwrites

### 2) `applescript-finder-file-info/SKILL.md`

**Scope:**
- Get file size and modification date
- Get file metadata (kind, name extension)

### 3) `applescript-finder-search/SKILL.md`

**Scope:**
- Find files by name or extension inside a folder (recursive search)
- Use Finder query syntax `every file of entire contents of folder` with filters

### 4) `applescript-finder-volumes/SKILL.md`

**Scope:**
- Mount network volume (`mount volume "smb://..."`)
- Eject volume (`eject disk "Name"`)

**Safety:**
- Confirm before mounting with embedded credentials

---

## Skill Content Requirements

Each skill should include:
- A short description of when to use it
- Example AppleScript snippet(s)
- Required parameters list (folder name, path, destination, etc.)
- A “missing info” checklist (ask user if not provided)

---

## Verification

1) `read_skill` returns proper snippets and guidance
2) Example run (safe): create folder on Desktop
3) Example run (destructive): delete file → confirmation required

---

## Rollback

Remove the skill directories under `margot-backend/skills/`.
