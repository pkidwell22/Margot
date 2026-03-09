---
name: applescript-volume
description: Control system audio volume, mute/unmute, and audio output
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - set volume
  - change volume
  - volume to
  - turn up volume
  - turn down volume
  - mute
  - unmute
  - sound level
  - audio volume
allowed_tools:
  - run_applescript
tags:
  - applescript
  - system
  - audio
  - volume
max_context_tokens: 1000
slash_commands:
  - applescript-volume

---

# Volume Control with AppleScript

## Overview

Use AppleScript to control macOS system audio volume, including setting specific levels, muting, and unmuting.

## Instructions

Volume can be set from 0-100 (percentage) or 0-7 (legacy scale). Use the `set volume` command for audio control.

## Example Scripts

### Set Volume to Specific Percentage

```applescript
set volume output volume 50
```

### Set Volume (0-100 scale)

```applescript
-- 0 = silent, 100 = max
set volume output volume 75
```

### Mute Audio

```applescript
set volume output muted true
```

### Unmute Audio

```applescript
set volume output muted false
```

### Toggle Mute

```applescript
set currentMute to output muted of (get volume settings)
set volume output muted (not currentMute)
if currentMute then
    return "Unmuted"
else
    return "Muted"
end if
```

### Get Current Volume Level

```applescript
set volumeSettings to get volume settings
set outputVol to output volume of volumeSettings
set isMuted to output muted of volumeSettings
if isMuted then
    return "Volume: " & outputVol & "% (muted)"
else
    return "Volume: " & outputVol & "%"
end if
```

### Increase Volume by 10%

```applescript
set currentVol to output volume of (get volume settings)
set newVol to currentVol + 10
if newVol > 100 then set newVol to 100
set volume output volume newVol
return "Volume set to " & newVol & "%"
```

### Decrease Volume by 10%

```applescript
set currentVol to output volume of (get volume settings)
set newVol to currentVol - 10
if newVol < 0 then set newVol to 0
set volume output volume newVol
return "Volume set to " & newVol & "%"
```

### Set Volume with Alert Sound

```applescript
set volume output volume 50
set volume alert volume 50
```

## Required Parameters

- **Volume level**: 0-100 for percentage, or relative adjustment (up/down)

## Notes

- Volume 0 is silent, 100 is maximum
- Mute preserves the volume level; unmuting restores it
- Alert volume controls system notification sounds separately
- Changes take effect immediately
