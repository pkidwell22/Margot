# Ticket 22: AppleScript Calendar & Reminders Skills

## Priority: P1 High
## Status: READY
## Estimated Effort: 60-90 minutes

---

## Problem Statement

We need AppleScript skills for Calendar and Reminders to support scheduling and task management workflows.

---

## Implementation

Create the following skills under `margot-backend/skills/`:

### 1) `applescript-calendar-event-create/SKILL.md`

**Scope:**
- Create a calendar event with summary, start/end time, location, notes

**Required frontmatter:**
- `agent_types: [coordinator]`
- `allowed-tools: [run_applescript]`
- `max_context_tokens: 1000`
- `tags: [applescript, calendar]`

**Missing info checklist:**
- Calendar name (default to user’s "Home" if not specified)
- Date, time, duration

### 2) `applescript-reminders-create/SKILL.md`

**Scope:**
- Create reminder with list name, title, notes/body, due date

### 3) `applescript-reminders-complete/SKILL.md`

**Scope:**
- Mark a reminder as completed by name (optionally in a list)

**Safety:**
- If multiple reminders match, ask for clarification before marking complete

---

## Verification

1) Create a calendar event 24 hours from now
2) Create a reminder in a named list
3) Complete a reminder (with confirmation if duplicates found)

---

## Rollback

Remove the skill directories under `margot-backend/skills/`.
