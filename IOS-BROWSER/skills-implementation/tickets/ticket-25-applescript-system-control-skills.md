# Ticket 25: AppleScript System Control Skills

## Priority: P1 High
## Status: READY
## Estimated Effort: 60-90 minutes

---

## Problem Statement

Add AppleScript skills for system-level controls: volume, mute, dark mode, sleep, restart/shutdown, and app launch/quit.

---

## Implementation

Create the following skills under `margot-backend/skills/`:

### 1) `applescript-system-volume/SKILL.md`

**Scope:**
- Set output volume (0-100)
- Mute/unmute

**Required frontmatter:**
- `agent_types: [coordinator]`
- `allowed-tools: [run_applescript]`
- `max_context_tokens: 800`
- `tags: [applescript, system, volume]`

### 2) `applescript-system-appearance/SKILL.md`

**Scope:**
- Toggle dark mode

### 3) `applescript-system-power/SKILL.md`

**Scope:**
- Sleep, restart, shutdown

**Safety:**
- Require explicit user confirmation before running any of these.

### 4) `applescript-app-launch-quit/SKILL.md`

**Scope:**
- Launch app (activate)
- Quit app

---

## Verification

1) Set volume to 50
2) Toggle dark mode
3) Launch Calculator and quit
4) Sleep/restart/shutdown should ask for confirmation

---

## Rollback

Remove the skill directories under `margot-backend/skills/`.
