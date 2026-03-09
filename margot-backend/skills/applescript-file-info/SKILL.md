---
name: applescript-file-info
description: Get file metadata like size, dates, and properties using Finder AppleScript
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - file size
  - file info
  - file details
  - modification date
  - when was file modified
  - when was file created
  - file properties
  - folder size
  - how big is
allowed_tools:
  - run_applescript
tags:
  - applescript
  - finder
  - files
  - metadata
max_context_tokens: 1200
slash_commands:
  - applescript-file-info

---

# File Information with AppleScript

## Overview

Use AppleScript to retrieve file and folder metadata through Finder, including size, dates, kind, and other properties.

## Instructions

Query Finder for file properties using the file's alias. Return relevant properties based on user's question.

## Example Scripts

### Get File Info (All Properties)

```applescript
tell application "Finder"
    set theFile to (POSIX file "/Users/user/Desktop/document.pdf" as alias)
    set fileInfo to ""
    set fileInfo to fileInfo & "Name: " & (name of theFile) & linefeed
    set fileInfo to fileInfo & "Size: " & (size of theFile) & " bytes" & linefeed
    set fileInfo to fileInfo & "Kind: " & (kind of theFile) & linefeed
    set fileInfo to fileInfo & "Created: " & (creation date of theFile) & linefeed
    set fileInfo to fileInfo & "Modified: " & (modification date of theFile)
    return fileInfo
end tell
```

### Get File Size (Human Readable)

```applescript
tell application "Finder"
    set theFile to (POSIX file "/Users/user/Desktop/video.mp4" as alias)
    set fileSize to size of theFile
    if fileSize > 1.0E+9 then
        return (round (fileSize / 1.0E+9) rounding to nearest) & " GB"
    else if fileSize > 1000000 then
        return (round (fileSize / 1000000) rounding to nearest) & " MB"
    else if fileSize > 1000 then
        return (round (fileSize / 1000) rounding to nearest) & " KB"
    else
        return fileSize & " bytes"
    end if
end tell
```

### Get Modification Date

```applescript
tell application "Finder"
    return modification date of (POSIX file "/Users/user/Desktop/file.txt" as alias)
end tell
```

### Get Creation Date

```applescript
tell application "Finder"
    return creation date of (POSIX file "/Users/user/Desktop/file.txt" as alias)
end tell
```

### Get Folder Item Count

```applescript
tell application "Finder"
    set theFolder to (POSIX file "/Users/user/Documents" as alias)
    set itemCount to count of items in theFolder
    return "Folder contains " & itemCount & " items"
end tell
```

### Check if File Exists

```applescript
tell application "System Events"
    return exists file "/Users/user/Desktop/test.txt"
end tell
```

## Required Parameters

- **Path**: Full path to the file or folder to inspect

## Notes

- File sizes are returned in bytes by default; convert for readability
- Dates include time in AppleScript's date format
- Use System Events to check file existence without triggering Finder
