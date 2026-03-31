---
name: applescript-app-launch
description: Open, launch, quit, and manage applications
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - open app
  - launch app
  - start app
  - open application
  - launch application
  - quit app
  - close app
  - quit application
  - close application
  - kill app
  - running apps
  - list apps
allowed_tools:
  - run_applescript
tags:
  - applescript
  - system
  - applications
  - launch
max_context_tokens: 1200
slash_commands:
  - applescript-app-launch

---

# Application Management with AppleScript

## Overview

Use AppleScript to launch, quit, and manage applications on macOS. Control app lifecycle and check running processes.

## Instructions

Use application names as they appear in the Applications folder. Some apps have different process names than display names.

## Example Scripts

### Open an Application

```applescript
tell application "Safari"
    activate
end tell
```

### Open App by Name

```applescript
tell application "Calculator" to activate
```

### Open App and Wait

```applescript
tell application "Notes"
    activate
    delay 1
end tell
return "Notes is ready"
```

### Quit an Application

```applescript
tell application "Safari" to quit
```

### Quit Without Saving (Force)

```applescript
tell application "TextEdit" to quit saving no
```

### Quit with Save Prompt

```applescript
tell application "Pages" to quit saving ask
```

### Check if App is Running

```applescript
tell application "System Events"
    set isRunning to exists process "Safari"
    if isRunning then
        return "Safari is running"
    else
        return "Safari is not running"
    end if
end tell
```

### List All Running Applications

```applescript
tell application "System Events"
    set appNames to name of every application process whose background only is false
    set output to ""
    repeat with appName in appNames
        set output to output & appName & linefeed
    end repeat
    return output
end tell
```

### Get Frontmost Application

```applescript
tell application "System Events"
    set frontApp to name of first application process whose frontmost is true
    return "Frontmost app: " & frontApp
end tell
```

### Bring App to Front

```applescript
tell application "Finder" to activate
```

### Hide an Application

```applescript
tell application "System Events"
    set visible of process "Finder" to false
end tell
```

### Show All Windows of App

```applescript
tell application "System Events"
    set visible of process "Safari" to true
end tell
tell application "Safari" to activate
```

### Open App at Login (add to Login Items)

```applescript
tell application "System Events"
    make login item at end with properties {path:"/Applications/Spotify.app", hidden:false}
end tell
```

### Open URL in Default Browser

```applescript
open location "https://www.google.com"
```

### Open File with Specific App

```applescript
tell application "Preview"
    open POSIX file "/Users/user/Desktop/document.pdf"
    activate
end tell
```

## Required Parameters

- **Application name**: The name of the app (e.g., "Safari", "Notes", "Calculator")

## Notes

- Use `activate` to bring app to front after launching
- `quit saving no` may cause data loss; use with caution
- Some apps (like Finder) cannot be fully quit
- Use System Events to check process state without launching the app
- App names are case-insensitive but should match the .app bundle name
