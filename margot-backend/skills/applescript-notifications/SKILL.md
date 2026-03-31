---
name: applescript-notifications
description: Display macOS system notifications and alerts
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - show notification
  - display notification
  - notify me
  - send notification
  - alert me
  - popup notification
allowed_tools:
  - run_applescript
tags:
  - applescript
  - notifications
  - ui
  - alerts
max_context_tokens: 1000
slash_commands:
  - applescript-notifications

---

# System Notifications with AppleScript

## Overview

Use AppleScript to display macOS notification center alerts. Notifications appear in the top-right corner and can include titles, messages, and sounds.

## Instructions

Use `display notification` for non-blocking notifications that appear in Notification Center. For modal alerts that require user response, see the applescript-dialogs skill.

## Example Scripts

### Simple Notification

```applescript
display notification "Your task is complete!"
```

### Notification with Title

```applescript
display notification "Download finished" with title "Margot"
```

### Notification with Title and Subtitle

```applescript
display notification "3 new messages" with title "Email" subtitle "From John, Sarah, Mike"
```

### Notification with Sound

```applescript
display notification "Timer complete" with title "Kitchen Timer" sound name "Glass"
```

### Custom Sound Notification

```applescript
-- Available sounds: Basso, Blow, Bottle, Frog, Funk, Glass, Hero, Morse, Ping, Pop, Purr, Sosumi, Submarine, Tink
display notification "Reminder!" with title "Margot" sound name "Hero"
```

### Notification After Delay

```applescript
delay 5
display notification "5 seconds have passed" with title "Timer"
```

### Notification from Script Completion

```applescript
-- Do some work
set result to "Operation completed successfully"
display notification result with title "Task Complete" sound name "Glass"
return result
```

### Silent Notification

```applescript
display notification "Silent update" with title "Background Task"
-- No sound name means silent
```

## Required Parameters

- **Message**: The notification body text
- **Title** (optional but recommended): The notification title

## Notes

- Notifications are non-blocking; script continues immediately
- Notifications appear in Notification Center
- Sound names correspond to files in /System/Library/Sounds/
- Notifications may be suppressed if Do Not Disturb is enabled
- Click behavior depends on app settings; AppleScript notifications cannot add action buttons
- For interactive dialogs that wait for user response, use the applescript-dialogs skill instead
