---
name: applescript-appearance
description: Toggle dark mode, light mode, and system appearance settings
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - dark mode
  - light mode
  - toggle dark mode
  - enable dark mode
  - disable dark mode
  - switch to dark
  - switch to light
  - appearance mode
  - system theme
allowed_tools:
  - run_applescript
tags:
  - applescript
  - system
  - appearance
  - dark mode
max_context_tokens: 1000
slash_commands:
  - applescript-appearance

---

# System Appearance with AppleScript

## Overview

Use AppleScript to control macOS appearance settings including dark mode, accent colors, and highlight colors.

## Instructions

System appearance is controlled through System Events. Dark mode toggles affect the entire system UI.

## Example Scripts

### Enable Dark Mode

```applescript
tell application "System Events"
    tell appearance preferences
        set dark mode to true
    end tell
end tell
return "Dark mode enabled"
```

### Enable Light Mode

```applescript
tell application "System Events"
    tell appearance preferences
        set dark mode to false
    end tell
end tell
return "Light mode enabled"
```

### Toggle Dark Mode

```applescript
tell application "System Events"
    tell appearance preferences
        set dark mode to not dark mode
        if dark mode then
            return "Switched to dark mode"
        else
            return "Switched to light mode"
        end if
    end tell
end tell
```

### Check Current Mode

```applescript
tell application "System Events"
    tell appearance preferences
        if dark mode then
            return "Currently in dark mode"
        else
            return "Currently in light mode"
        end if
    end tell
end tell
```

### Get All Appearance Settings

```applescript
tell application "System Events"
    tell appearance preferences
        set modeText to "Mode: "
        if dark mode then
            set modeText to modeText & "Dark"
        else
            set modeText to modeText & "Light"
        end if
        return modeText
    end tell
end tell
```

## Required Parameters

None required - commands toggle or set specific states.

## Notes

- Dark mode changes apply system-wide immediately
- Some apps may need to be restarted to fully reflect the change
- Accent color and highlight color can also be changed but have limited AppleScript support
- The "Auto" appearance setting (follows sunrise/sunset) is controlled in System Settings, not easily via AppleScript
