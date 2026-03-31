---
name: applescript-keystrokes
description: Simulate keyboard input, keystrokes, and shortcuts
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - type text
  - press key
  - keyboard shortcut
  - keystroke
  - key press
  - simulate typing
  - hotkey
allowed_tools:
  - run_applescript
tags:
  - applescript
  - keyboard
  - automation
  - ui
max_context_tokens: 1200
slash_commands:
  - applescript-keystrokes

---

# Keyboard Simulation with AppleScript

## Overview

Use AppleScript to simulate keyboard input including typing text, pressing keys, and executing keyboard shortcuts via System Events.

## Instructions

Keyboard automation requires accessibility permissions. Use System Events to send keystrokes to the frontmost application or a specific app.

## Example Scripts

### Type Text

```applescript
tell application "System Events"
    keystroke "Hello, World!"
end tell
```

### Type with Delay Between Characters

```applescript
tell application "System Events"
    keystroke "Hello" using {}
    delay 0.5
    keystroke " World"
end tell
```

### Press Return/Enter

```applescript
tell application "System Events"
    keystroke return
end tell
```

### Press Tab

```applescript
tell application "System Events"
    keystroke tab
end tell
```

### Press Escape

```applescript
tell application "System Events"
    key code 53
end tell
```

### Keyboard Shortcut: Command+C (Copy)

```applescript
tell application "System Events"
    keystroke "c" using command down
end tell
```

### Keyboard Shortcut: Command+V (Paste)

```applescript
tell application "System Events"
    keystroke "v" using command down
end tell
```

### Keyboard Shortcut: Command+Shift+S (Save As)

```applescript
tell application "System Events"
    keystroke "s" using {command down, shift down}
end tell
```

### Keyboard Shortcut: Command+Option+Escape (Force Quit)

```applescript
tell application "System Events"
    keystroke escape using {command down, option down}
end tell
```

### Arrow Keys

```applescript
tell application "System Events"
    -- key codes: left=123, right=124, down=125, up=126
    key code 125 -- down arrow
end tell
```

### Function Keys

```applescript
tell application "System Events"
    -- F1=122, F2=120, F3=99, F4=118, F5=96, F6=97, F7=98, F8=100, F9=101, F10=109, F11=103, F12=111
    key code 96 -- F5
end tell
```

### Type in Specific Application

```applescript
tell application "TextEdit"
    activate
end tell
delay 0.5
tell application "System Events"
    keystroke "Hello from Margot!"
end tell
```

### Select All and Copy

```applescript
tell application "System Events"
    keystroke "a" using command down
    delay 0.2
    keystroke "c" using command down
end tell
return "Copied to clipboard"
```

### Undo

```applescript
tell application "System Events"
    keystroke "z" using command down
end tell
```

### Switch Applications (Command+Tab)

```applescript
tell application "System Events"
    keystroke tab using command down
end tell
```

### Spotlight (Command+Space)

```applescript
tell application "System Events"
    keystroke space using command down
end tell
```

### Common Key Codes Reference

```applescript
-- Reference for key codes:
-- Return: 36, Tab: 48, Space: 49, Delete: 51, Escape: 53
-- Arrow Left: 123, Arrow Right: 124, Arrow Down: 125, Arrow Up: 126
-- F1: 122, F2: 120, F3: 99, F4: 118, F5: 96, F6: 97
-- F7: 98, F8: 100, F9: 101, F10: 109, F11: 103, F12: 111
```

## Required Parameters

- **Text or key**: What to type or which key to press
- **Modifiers** (optional): command, option, shift, control

## Notes

- Requires accessibility permissions for System Events
- Small delays may be needed between keystrokes for reliability
- Use `key code` for special keys, `keystroke` for characters
- Target app should be frontmost or activated first
- Modifiers: `command down`, `option down`, `shift down`, `control down`
