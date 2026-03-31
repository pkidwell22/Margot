---
name: applescript-power
description: Sleep, restart, shutdown, and power management commands
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - sleep computer
  - put to sleep
  - sleep mac
  - restart computer
  - restart mac
  - shutdown
  - shut down
  - turn off computer
  - log out
allowed_tools:
  - run_applescript
tags:
  - applescript
  - system
  - power
  - sleep
  - restart
max_context_tokens: 1000
slash_commands:
  - applescript-power

---

# Power Management with AppleScript

## Overview

Use AppleScript to control macOS power states including sleep, restart, shutdown, and logout. These are destructive operations that require user confirmation.

## Instructions

**IMPORTANT**: Always confirm with the user before executing power commands. These operations will interrupt work and may cause data loss if documents are unsaved.

## Example Scripts

### Put Display to Sleep

```applescript
tell application "System Events" to sleep
```

### Put Computer to Sleep

```applescript
tell application "System Events"
    sleep
end tell
```

### Restart (with confirmation dialog)

```applescript
tell application "System Events"
    restart
end tell
```

### Shutdown (with confirmation dialog)

```applescript
tell application "System Events"
    shut down
end tell
```

### Log Out Current User

```applescript
tell application "System Events"
    log out
end tell
```

### Lock Screen

```applescript
tell application "System Events" to keystroke "q" using {control down, command down}
```

### Alternative Lock Screen

```applescript
do shell script "/System/Library/CoreServices/Menu\\ Extras/User.menu/Contents/Resources/CGSession -suspend"
```

### Start Screen Saver

```applescript
tell application "System Events"
    start current screen saver
end tell
```

### Wake Display (if asleep)

```applescript
do shell script "caffeinate -u -t 1"
```

### Prevent Sleep Temporarily

```applescript
-- Prevent sleep for 1 hour (3600 seconds)
do shell script "caffeinate -t 3600 &"
return "Preventing sleep for 1 hour"
```

## Required Parameters

None required for most commands, but always confirm the intended action.

## Notes

- **Restart and shutdown will prompt the user** to save unsaved documents
- Sleep is reversible and generally safe
- Lock screen does not close applications
- These commands are blocked by the safety filter; user must confirm before execution
- Use `caffeinate` to prevent sleep during long-running tasks
