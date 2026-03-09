---
name: applescript-search
description: Search for files by name, extension, or content using Finder and Spotlight
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - find files
  - search files
  - search for files
  - find documents
  - spotlight search
  - locate file
  - where is file
  - files named
  - files with extension
allowed_tools:
  - run_applescript
tags:
  - applescript
  - finder
  - spotlight
  - search
max_context_tokens: 1200
slash_commands:
  - applescript-search

---

# File Search with AppleScript

## Overview

Use AppleScript to search for files using Finder or Spotlight (mdfind). Spotlight provides fast, indexed searches across the entire system.

## Instructions

Use `mdfind` (Spotlight) for fast searches, or Finder for browsing folder contents. Return file paths for user reference.

## Example Scripts

### Spotlight Search by Filename

```applescript
do shell script "mdfind 'kMDItemFSName == \"*report*\"' | head -20"
```

### Spotlight Search by Extension

```applescript
do shell script "mdfind 'kMDItemFSName == \"*.pdf\"' -onlyin ~/Documents | head -20"
```

### Search in Specific Folder

```applescript
do shell script "mdfind -onlyin ~/Desktop 'kMDItemFSName == \"*.png\"'"
```

### Search by File Content

```applescript
do shell script "mdfind 'kMDItemTextContent == \"*quarterly report*\"' | head -10"
```

### Search by Kind (Documents, Images, etc.)

```applescript
do shell script "mdfind 'kMDItemKind == \"PDF Document\"' -onlyin ~/Downloads | head -10"
```

### Search Recently Modified Files

```applescript
do shell script "mdfind 'kMDItemFSContentChangeDate >= $time.today(-7)' -onlyin ~/Documents | head -20"
```

### Finder: List Folder Contents

```applescript
tell application "Finder"
    set fileList to name of every file of (POSIX file "/Users/user/Desktop" as alias)
    return fileList
end tell
```

### Finder: Find Files by Extension

```applescript
tell application "Finder"
    set pdfFiles to every file of (POSIX file "/Users/user/Documents" as alias) whose name extension is "pdf"
    set fileNames to {}
    repeat with aFile in pdfFiles
        set end of fileNames to (POSIX path of (aFile as alias))
    end repeat
    return fileNames
end tell
```

### Count Files by Type

```applescript
do shell script "mdfind 'kMDItemFSName == \"*.jpg\"' -onlyin ~/Pictures | wc -l"
```

## Required Parameters

- **Search term**: What to search for (filename, extension, or content)
- **Location** (optional): Folder to search within (defaults to home directory)

## Notes

- mdfind uses Spotlight index; newly created files may take a moment to appear
- Use `-onlyin` to limit search scope and improve speed
- Pipe to `head -N` to limit results for large result sets
- Common kMDItem attributes: kMDItemFSName (filename), kMDItemKind (file type), kMDItemTextContent (content)
