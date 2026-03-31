---
name: applescript-terminal
description: Control Terminal.app and run interactive commands
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - open terminal
  - terminal window
  - run in terminal
  - new terminal
  - terminal tab
allowed_tools:
  - run_applescript
tags:
  - applescript
  - terminal
  - shell
  - interactive
max_context_tokens: 1200
slash_commands:
  - applescript-terminal

---

# Terminal.app Control with AppleScript

## Overview

Use AppleScript to control Terminal.app - open windows, run commands, and interact with terminal sessions. Unlike `do shell script`, Terminal commands are interactive and visible.

## Instructions

Terminal.app provides interactive shell sessions. Commands are typed into the terminal and their output is visible to the user.

## Example Scripts

### Open Terminal

```applescript
tell application "Terminal"
    activate
end tell
```

### Open Terminal and Run Command

```applescript
tell application "Terminal"
    activate
    do script "ls -la"
end tell
```

### Run Command in New Window

```applescript
tell application "Terminal"
    do script "htop"
    activate
end tell
```

### Run Command in New Tab

```applescript
tell application "Terminal"
    activate
    tell application "System Events"
        keystroke "t" using command down
    end tell
    delay 0.5
    do script "top" in front window
end tell
```

### Run Command in Existing Window

```applescript
tell application "Terminal"
    if (count of windows) > 0 then
        do script "pwd" in front window
    else
        do script "pwd"
    end if
    activate
end tell
```

### Open Terminal at Specific Directory

```applescript
tell application "Terminal"
    do script "cd ~/Projects && ls"
    activate
end tell
```

### Run Multiple Commands

```applescript
tell application "Terminal"
    do script "cd ~/Desktop && mkdir TestFolder && cd TestFolder && pwd"
    activate
end tell
```

### Run SSH Connection

```applescript
tell application "Terminal"
    do script "ssh user@server.example.com"
    activate
end tell
```

### Run with Custom Title

```applescript
tell application "Terminal"
    do script "echo -n -e \"\\033]0;My Custom Title\\007\""
    activate
end tell
```

### Close Terminal Window

```applescript
tell application "Terminal"
    close front window
end tell
```

### Get Terminal Content

```applescript
tell application "Terminal"
    set terminalContent to contents of front window
    return terminalContent
end tell
```

### Check if Command is Running

```applescript
tell application "Terminal"
    if busy of front window then
        return "Command is still running"
    else
        return "Terminal is idle"
    end if
end tell
```

### Set Terminal Size

```applescript
tell application "Terminal"
    set bounds of front window to {100, 100, 800, 600}
end tell
```

### Run Python Interactive

```applescript
tell application "Terminal"
    do script "python3"
    activate
end tell
```

### Run with Environment Setup

```applescript
tell application "Terminal"
    do script "source ~/.zshrc && nvm use 18 && npm start"
    activate
end tell
```

### Clear Terminal

```applescript
tell application "Terminal"
    do script "clear" in front window
end tell
```

### Open Multiple Windows

```applescript
tell application "Terminal"
    do script "echo 'Window 1'"
    do script "echo 'Window 2'"
    activate
end tell
```

## Required Parameters

- **Command**: The command to run in Terminal

## Notes

- Terminal.app runs interactive shells (zsh/bash with full profile)
- Commands are visible to the user in the terminal window
- `do script` opens a new window unless you specify `in front window`
- For non-interactive commands that just need output, use `do shell script` instead
- Terminal windows persist after command completion
- Use `activate` to bring Terminal to front
- SSH and other interactive commands work well with Terminal
