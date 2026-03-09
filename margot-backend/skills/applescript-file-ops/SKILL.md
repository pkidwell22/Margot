---
name: applescript-file-ops
description: Create, move, copy, rename, and delete files/folders using Finder AppleScript
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - create folder
  - make folder
  - new folder
  - move file
  - move folder
  - copy file
  - copy folder
  - rename file
  - rename folder
  - delete file
  - delete folder
  - trash file
  - trash folder
allowed_tools:
  - run_applescript
tags:
  - applescript
  - finder
  - files
  - folders
max_context_tokens: 1500
slash_commands:
  - applescript-file-ops

---

# File Operations with AppleScript

## Overview

Use AppleScript to perform file and folder operations through Finder. This provides native macOS file management with proper permissions and Finder integration.

## Instructions

Always use POSIX paths (forward slashes) and convert them for Finder operations. The Desktop and common locations have shortcuts.

## Example Scripts

### Create a Folder

```applescript
tell application "Finder"
    make new folder at desktop with properties {name:"My New Folder"}
end tell
```

### Create Folder at Specific Path

```applescript
tell application "Finder"
    make new folder at (POSIX file "/Users/user/Documents" as alias) with properties {name:"Project Files"}
end tell
```

### Move a File

```applescript
tell application "Finder"
    move (POSIX file "/Users/user/Desktop/file.txt" as alias) to (POSIX file "/Users/user/Documents" as alias)
end tell
```

### Copy a File

```applescript
tell application "Finder"
    duplicate (POSIX file "/Users/user/Desktop/file.txt" as alias) to (POSIX file "/Users/user/Documents" as alias)
end tell
```

### Rename a File or Folder

```applescript
tell application "Finder"
    set name of (POSIX file "/Users/user/Desktop/old_name.txt" as alias) to "new_name.txt"
end tell
```

### Move to Trash (Safe Delete)

```applescript
tell application "Finder"
    move (POSIX file "/Users/user/Desktop/unwanted_file.txt" as alias) to trash
end tell
```

### Create Nested Folders

```applescript
do shell script "mkdir -p ~/Desktop/Project/src/components"
```

## Required Parameters

- **Path**: Full path to the file/folder (POSIX format preferred)
- **Destination**: For move/copy operations, the target folder path
- **New name**: For rename operations, the new filename

## Notes

- Always confirm destructive operations (delete/trash) with the user first
- Use `POSIX file ... as alias` to convert paths for Finder
- Desktop Commander tools may be faster for simple operations; use AppleScript when Finder integration is needed
