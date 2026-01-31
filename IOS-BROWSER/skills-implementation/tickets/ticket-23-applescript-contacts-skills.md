# Ticket 23: AppleScript Contacts Skills

## Priority: P2 Medium
## Status: READY
## Estimated Effort: 45-60 minutes

---

## Problem Statement

Add AppleScript skills for Contacts to create contacts and retrieve contact info.

---

## Implementation

Create the following skills under `margot-backend/skills/`:

### 1) `applescript-contacts-create/SKILL.md`

**Scope:**
- Create a new contact with first/last name
- Add phone(s) and email(s)

**Required frontmatter:**
- `agent_types: [coordinator]`
- `allowed-tools: [run_applescript]`
- `max_context_tokens: 900`
- `tags: [applescript, contacts]`

**Missing info checklist:**
- First name / last name
- Phone/email labels and values

### 2) `applescript-contacts-read/SKILL.md`

**Scope:**
- Retrieve emails and phone numbers for a named contact

**Safety:**
- If multiple contacts match, ask the user to clarify which contact

---

## Verification

1) Create a test contact
2) Fetch emails for that contact

---

## Rollback

Remove the skill directories under `margot-backend/skills/`.
