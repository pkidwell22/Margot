# Ticket 26: AppleScript UI + Shell Skills

## Priority: P2 Medium
## Status: READY
## Estimated Effort: 60-90 minutes

---

## Problem Statement

Add AppleScript skills for user interaction and shell/terminal automation: notifications, dialogs, keystrokes, speech, and command execution.

---

## Implementation

Create the following skills under `margot-backend/skills/`:

### 1) `applescript-notifications/SKILL.md`

**Scope:**
- `display notification` with title/subtitle

### 2) `applescript-dialogs/SKILL.md`

**Scope:**
- `display dialog` with input and buttons

### 3) `applescript-keystrokes/SKILL.md`

**Scope:**
- `System Events` keystroke/shortcut examples

**Safety:**
- Require explicit confirmation for UI automation if it affects frontmost apps
- Mention Accessibility permissions requirement

### 4) `applescript-tts/SKILL.md`

**Scope:**
- `say "..."` text-to-speech

### 5) `applescript-shell-command/SKILL.md`

**Scope:**
- `do shell script "..."`

**Safety:**
- Require explicit confirmation for shell commands that modify files or system state

### 6) `applescript-terminal-command/SKILL.md`

**Scope:**
- `tell application "Terminal" to do script "..."`

---

## Verification

1) Post a test notification
2) Show a dialog prompt
3) Run a harmless shell command (e.g., `date`)
4) Run a Terminal command (e.g., `echo Hello`)

---

## Rollback

Remove the skill directories under `margot-backend/skills/`.
