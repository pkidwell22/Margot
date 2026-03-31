---
name: applescript-shortcuts-lights
description: Run the "Turn off lights" shortcut in the macOS Shortcuts app
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - turn off lights
  - turn the lights off
  - turn off the lights
  - lights off
  - shut off lights
  - switch off lights
allowed_tools:
  - run_applescript
tags:
  - applescript
  - shortcuts
  - smart-home
  - lights
max_context_tokens: 800
slash_commands:
  - applescript-shortcuts-lights

---

# Turn Off Lights with Shortcuts

## Overview

Use AppleScript to run a named Shortcut in the macOS Shortcuts app. This skill is specifically for the "Turn off lights" shortcut.

## Instructions

When the user asks to turn off the lights (including when Patrick asks), run the Shortcuts app command named "Turn off lights". Do not ask for confirmation unless the shortcut name is missing or execution fails.

## Example Script

```applescript
tell application "Shortcuts" to run shortcut "Turn off lights"
```

## Troubleshooting

If the shortcut is not found, ask for the exact shortcut name or list shortcuts with:

```applescript
tell application "Shortcuts Events" to get name of every shortcut
```

## Notes

- macOS may prompt for Automation permission the first time the Shortcuts app is controlled
- Shortcut names are case-sensitive
- Confirm success by returning a brief acknowledgement if the command runs without errors
