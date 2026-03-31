---
name: applescript-shell
description: Run shell commands via AppleScript do shell script
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - run command
  - shell command
  - do shell script
  - execute command
  - bash command
  - terminal command via applescript
allowed_tools:
  - run_applescript
tags:
  - applescript
  - shell
  - terminal
  - commands
max_context_tokens: 1200
slash_commands:
  - applescript-shell

---

# Shell Commands with AppleScript

## Overview

Use AppleScript's `do shell script` to execute shell commands and capture their output. This provides access to Unix commands and scripts from within AppleScript.

## Instructions

Shell commands run in a non-interactive environment. Use full paths for executables when needed. Commands run synchronously unless backgrounded.

## Example Scripts

### Simple Command

```applescript
do shell script "date"
```

### List Directory Contents

```applescript
do shell script "ls -la ~/Desktop"
```

### Get System Information

```applescript
do shell script "uname -a"
```

### Check Disk Space

```applescript
do shell script "df -h"
```

### Get Current User

```applescript
do shell script "whoami"
```

### Run Python Script

```applescript
do shell script "/usr/bin/python3 -c 'print(2 + 2)'"
```

### Run with Environment Variables

```applescript
do shell script "export MY_VAR='hello' && echo $MY_VAR"
```

### Pipe Commands

```applescript
do shell script "cat /etc/hosts | grep localhost"
```

### Command with Arguments

```applescript
do shell script "grep -r 'TODO' ~/Projects/myproject"
```

### Check if Process is Running

```applescript
try
    do shell script "pgrep -x 'Safari'"
    return "Safari is running"
on error
    return "Safari is not running"
end try
```

### Get Network Information

```applescript
do shell script "ipconfig getifaddr en0"
```

### Create and Write File

```applescript
do shell script "echo 'Hello, World!' > ~/Desktop/test.txt"
return "File created"
```

### Append to File

```applescript
do shell script "echo 'New line' >> ~/Desktop/test.txt"
```

### Run Command as Admin

```applescript
do shell script "sudo echo 'Admin command'" with administrator privileges
```

### Background Process

```applescript
do shell script "sleep 60 &"
return "Background process started"
```

### Capture Command Output

```applescript
set result to do shell script "ls ~/Desktop | wc -l"
return "Desktop has " & result & " items"
```

### Chain Multiple Commands

```applescript
do shell script "cd ~/Desktop && mkdir NewFolder && cd NewFolder && touch file.txt"
return "Folder and file created"
```

### Error Handling

```applescript
try
    do shell script "cat /nonexistent/file.txt"
on error errMsg
    return "Error: " & errMsg
end try
```

### Get Script Output as List

```applescript
set output to do shell script "ls ~/Desktop"
set AppleScript's text item delimiters to linefeed
set fileList to text items of output
return fileList
```

### Run Script File

```applescript
do shell script "bash ~/scripts/myscript.sh"
```

## Required Parameters

- **Command**: The shell command to execute

## Notes

- Commands run in a clean environment (not your interactive shell)
- PATH may not include all directories; use full paths when needed
- `with administrator privileges` prompts for password
- Output is captured and returned as a string
- Backgrounded commands (`&`) return immediately
- For complex scripts, consider writing to a file and executing it
- Desktop Commander tools may be preferred for file operations
