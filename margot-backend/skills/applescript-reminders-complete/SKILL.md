---
name: applescript-reminders-complete
description: Mark reminders as complete or delete reminders
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - complete reminder
  - mark reminder done
  - mark reminder complete
  - finish reminder
  - done with reminder
  - check off reminder
  - delete reminder
  - remove reminder
allowed_tools:
  - run_applescript
tags:
  - applescript
  - reminders
  - tasks
  - productivity
max_context_tokens: 1200
slash_commands:
  - applescript-reminders-complete

---

# Complete and Manage Reminders with AppleScript

## Overview

Use AppleScript to mark reminders as complete, uncomplete them, or delete them from the Reminders app.

## Instructions

Search for reminders by name and modify their completed status. Always confirm before deleting reminders.

## Example Scripts

### Mark Reminder as Complete by Name

```applescript
tell application "Reminders"
    set targetReminders to (every reminder whose name contains "Buy groceries" and completed is false)
    repeat with r in targetReminders
        set completed of r to true
    end repeat
    return "Marked " & (count of targetReminders) & " reminder(s) as complete"
end tell
```

### Mark Reminder Complete in Specific List

```applescript
tell application "Reminders"
    tell list "Shopping"
        set targetReminders to (every reminder whose name is "Pick up dry cleaning" and completed is false)
        repeat with r in targetReminders
            set completed of r to true
        end repeat
    end tell
end tell
return "Reminder completed"
```

### Mark All Reminders in List as Complete

```applescript
tell application "Reminders"
    tell list "Today"
        set incompleteReminders to (every reminder whose completed is false)
        repeat with r in incompleteReminders
            set completed of r to true
        end repeat
        return "Completed " & (count of incompleteReminders) & " reminders"
    end tell
end tell
```

### Uncomplete a Reminder (Mark as Not Done)

```applescript
tell application "Reminders"
    set targetReminders to (every reminder whose name contains "Submit report" and completed is true)
    repeat with r in targetReminders
        set completed of r to false
    end repeat
    return "Reminder marked as incomplete"
end tell
```

### Delete a Reminder

```applescript
tell application "Reminders"
    set targetReminders to (every reminder whose name is "Old task")
    repeat with r in targetReminders
        delete r
    end repeat
end tell
return "Reminder deleted"
```

### Delete All Completed Reminders in List

```applescript
tell application "Reminders"
    tell list "Groceries"
        set completedReminders to (every reminder whose completed is true)
        set countDeleted to count of completedReminders
        repeat with r in completedReminders
            delete r
        end repeat
        return "Deleted " & countDeleted & " completed reminders"
    end tell
end tell
```

### Find and Show Matching Reminders

```applescript
tell application "Reminders"
    set matchingReminders to (every reminder whose name contains "call")
    set output to ""
    repeat with r in matchingReminders
        set output to output & name of r
        if completed of r then
            set output to output & " (completed)"
        end if
        set output to output & linefeed
    end repeat
    if output is "" then
        return "No reminders found matching 'call'"
    else
        return output
    end if
end tell
```

### Count Incomplete Reminders

```applescript
tell application "Reminders"
    set incompleteCount to count of (every reminder whose completed is false)
    return "You have " & incompleteCount & " incomplete reminders"
end tell
```

### Get Details of a Reminder

```applescript
tell application "Reminders"
    set targetReminder to first reminder whose name contains "Submit report"
    set reminderInfo to "Name: " & name of targetReminder & linefeed
    set reminderInfo to reminderInfo & "Completed: " & completed of targetReminder & linefeed
    if due date of targetReminder is not missing value then
        set reminderInfo to reminderInfo & "Due: " & due date of targetReminder & linefeed
    end if
    if body of targetReminder is not missing value then
        set reminderInfo to reminderInfo & "Notes: " & body of targetReminder
    end if
    return reminderInfo
end tell
```

## Required Parameters

- **Reminder name or search term**: To find the reminder to complete/delete

## Notes

- Use `name contains` for partial matching, `name is` for exact matching
- Completed reminders remain in the list unless deleted
- Deleted reminders cannot be recovered
- Always confirm deletion with the user first
