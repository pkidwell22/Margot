---
name: applescript-dialogs
description: Display dialog boxes for user input and confirmations
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - show dialog
  - ask user
  - prompt user
  - confirm with user
  - input dialog
  - get input
  - user prompt
allowed_tools:
  - run_applescript
tags:
  - applescript
  - dialogs
  - ui
  - input
max_context_tokens: 1200
slash_commands:
  - applescript-dialogs

---

# Dialog Boxes with AppleScript

## Overview

Use AppleScript to display modal dialog boxes that require user interaction. Dialogs block script execution until the user responds.

## Instructions

Dialogs can display messages, get text input, or present choices. Use appropriate dialog type based on what information you need from the user.

## Example Scripts

### Simple Message Dialog

```applescript
display dialog "Hello! This is a message."
```

### Dialog with Custom Title

```applescript
display dialog "Operation completed successfully" with title "Margot"
```

### Dialog with Custom Buttons

```applescript
display dialog "Do you want to continue?" buttons {"Cancel", "Continue"} default button "Continue"
```

### Dialog with Three Buttons

```applescript
set response to display dialog "Save changes?" buttons {"Don't Save", "Cancel", "Save"} default button "Save"
return button returned of response
```

### Text Input Dialog

```applescript
set response to display dialog "Enter your name:" default answer ""
return text returned of response
```

### Text Input with Default Value

```applescript
set response to display dialog "Enter filename:" default answer "untitled.txt" with title "Save As"
return text returned of response
```

### Password Input (Hidden)

```applescript
set response to display dialog "Enter password:" default answer "" with hidden answer
return text returned of response
```

### Dialog with Icon

```applescript
-- Icons: stop, note, caution
display dialog "Are you sure you want to delete this?" with icon caution buttons {"Cancel", "Delete"} default button "Cancel"
```

### Alert Dialog

```applescript
display alert "Warning" message "This action cannot be undone." as warning buttons {"Cancel", "Proceed"} default button "Cancel"
```

### Informational Alert

```applescript
display alert "Information" message "Your files have been backed up successfully." as informational
```

### Choose from List

```applescript
set options to {"Option 1", "Option 2", "Option 3"}
set chosen to choose from list options with title "Select an Option" with prompt "Choose one:"
if chosen is false then
    return "User cancelled"
else
    return item 1 of chosen
end if
```

### Multiple Selection List

```applescript
set options to {"Red", "Green", "Blue", "Yellow"}
set chosen to choose from list options with title "Colors" with prompt "Select colors:" with multiple selections allowed
return chosen
```

### File Selection Dialog

```applescript
set selectedFile to choose file with prompt "Select a file:"
return POSIX path of selectedFile
```

### Folder Selection Dialog

```applescript
set selectedFolder to choose folder with prompt "Select a folder:"
return POSIX path of selectedFolder
```

### Save File Dialog

```applescript
set saveLocation to choose file name with prompt "Save as:" default name "document.txt"
return POSIX path of saveLocation
```

## Required Parameters

- **Message**: The dialog message or prompt
- **Buttons** (optional): Custom button labels
- **Default answer** (optional): For text input dialogs

## Notes

- Dialogs are modal and block script execution
- Default button can be set for keyboard accessibility
- Use `with icon` for visual emphasis (stop, note, caution)
- `choose from list` returns false if cancelled, or a list of selected items
- File dialogs integrate with Finder
- For non-blocking notifications, use the applescript-notifications skill
