---
name: applescript-volumes
description: Mount network volumes, eject disks, and list connected drives
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - mount volume
  - mount drive
  - connect to server
  - eject disk
  - eject drive
  - unmount
  - list drives
  - list volumes
  - connected drives
  - external drives
allowed_tools:
  - run_applescript
tags:
  - applescript
  - finder
  - volumes
  - drives
  - network
max_context_tokens: 1200
slash_commands:
  - applescript-volumes

---

# Volume Management with AppleScript

## Overview

Use AppleScript to mount network shares, eject disks, and manage connected volumes through Finder.

## Instructions

Volume operations require proper paths for network shares (smb://, afp://) or disk names for local volumes. Always confirm before ejecting.

## Example Scripts

### List All Mounted Volumes

```applescript
tell application "Finder"
    set volumeList to name of every disk
    return volumeList
end tell
```

### List External Drives Only

```applescript
tell application "Finder"
    set externalDisks to name of every disk whose ejectable is true
    return externalDisks
end tell
```

### Get Volume Details

```applescript
tell application "Finder"
    set volumeInfo to ""
    repeat with aDisk in (every disk)
        set volumeInfo to volumeInfo & name of aDisk & ": "
        set volumeInfo to volumeInfo & (round ((capacity of aDisk) / 1.0E+9)) & " GB total, "
        set volumeInfo to volumeInfo & (round ((free space of aDisk) / 1.0E+9)) & " GB free"
        set volumeInfo to volumeInfo & linefeed
    end repeat
    return volumeInfo
end tell
```

### Mount SMB Network Share

```applescript
tell application "Finder"
    mount volume "smb://server.local/ShareName"
end tell
```

### Mount SMB with Credentials

```applescript
tell application "Finder"
    mount volume "smb://username:password@server.local/ShareName"
end tell
```

### Mount AFP Share

```applescript
tell application "Finder"
    mount volume "afp://server.local/ShareName"
end tell
```

### Eject a Volume

```applescript
tell application "Finder"
    eject disk "USB Drive"
end tell
```

### Eject All External Drives

```applescript
tell application "Finder"
    eject (every disk whose ejectable is true)
end tell
```

### Check if Volume is Mounted

```applescript
tell application "Finder"
    set volumeNames to name of every disk
    if volumeNames contains "ShareName" then
        return "Volume is mounted"
    else
        return "Volume is not mounted"
    end if
end tell
```

### Open Volume in Finder

```applescript
tell application "Finder"
    open disk "Macintosh HD"
    activate
end tell
```

## Required Parameters

- **Volume path**: For mounting - smb:// or afp:// URL
- **Volume name**: For ejecting - the disk name as shown in Finder

## Notes

- Network credentials in URLs are visible; prefer using Keychain for saved credentials
- Always confirm with user before ejecting to prevent data loss
- Some volumes (startup disk) cannot be ejected
- Use `ejectable is true` to filter to removable/external drives
