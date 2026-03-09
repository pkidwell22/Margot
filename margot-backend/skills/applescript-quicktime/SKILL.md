---
name: applescript-quicktime
description: Control QuickTime Player for video playback
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - play video
  - open video
  - quicktime
  - play movie
  - pause video
  - video player
allowed_tools:
  - run_applescript
tags:
  - applescript
  - quicktime
  - video
  - media
max_context_tokens: 1200
slash_commands:
  - applescript-quicktime

---

# QuickTime Player Control with AppleScript

## Overview

Use AppleScript to control QuickTime Player for video playback - open files, play, pause, and control playback.

## Instructions

QuickTime can open various video formats. Provide full file paths for opening videos. Most commands work on the frontmost document.

## Example Scripts

### Open a Video File

```applescript
tell application "QuickTime Player"
    open POSIX file "/Users/user/Movies/video.mp4"
    activate
end tell
```

### Play

```applescript
tell application "QuickTime Player"
    play document 1
end tell
```

### Pause

```applescript
tell application "QuickTime Player"
    pause document 1
end tell
```

### Stop

```applescript
tell application "QuickTime Player"
    stop document 1
end tell
```

### Play/Pause Toggle

```applescript
tell application "QuickTime Player"
    if playing of document 1 then
        pause document 1
    else
        play document 1
    end if
end tell
```

### Get Current Time

```applescript
tell application "QuickTime Player"
    set currentTime to current time of document 1
    set totalDuration to duration of document 1
    return "Position: " & currentTime & " / " & totalDuration & " seconds"
end tell
```

### Skip Forward 30 Seconds

```applescript
tell application "QuickTime Player"
    set current time of document 1 to (current time of document 1) + 30
end tell
```

### Skip Backward 30 Seconds

```applescript
tell application "QuickTime Player"
    set newTime to (current time of document 1) - 30
    if newTime < 0 then set newTime to 0
    set current time of document 1 to newTime
end tell
```

### Go to Beginning

```applescript
tell application "QuickTime Player"
    set current time of document 1 to 0
end tell
```

### Set Volume

```applescript
tell application "QuickTime Player"
    set audio volume of document 1 to 0.5
end tell
```

### Mute/Unmute

```applescript
tell application "QuickTime Player"
    set muted of document 1 to true
end tell
```

### Enter Full Screen

```applescript
tell application "QuickTime Player"
    activate
    tell application "System Events"
        keystroke "f" using {command down, control down}
    end tell
end tell
```

### Exit Full Screen

```applescript
tell application "System Events"
    key code 53 -- Escape key
end tell
```

### Get Video Properties

```applescript
tell application "QuickTime Player"
    set doc to document 1
    set info to "Name: " & name of doc & linefeed
    set info to info & "Duration: " & (duration of doc) & " seconds" & linefeed
    set info to info & "Playing: " & (playing of doc) & linefeed
    set info to info & "Muted: " & (muted of doc)
    return info
end tell
```

### Close Video

```applescript
tell application "QuickTime Player"
    close document 1
end tell
```

### Start New Screen Recording

```applescript
tell application "QuickTime Player"
    activate
    new screen recording
end tell
```

### Start New Movie Recording

```applescript
tell application "QuickTime Player"
    activate
    new movie recording
end tell
```

## Required Parameters

- **File path**: For opening video files (POSIX path format)

## Notes

- QuickTime Player launches automatically when opening files
- Audio volume ranges from 0.0 to 1.0
- Time values are in seconds
- Screen/movie recording requires user interaction to start/stop
- Supported formats: MOV, MP4, M4V, and many others
