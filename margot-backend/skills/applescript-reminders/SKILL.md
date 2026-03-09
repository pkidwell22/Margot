---
name: applescript-reminders
description: Create reminders with due dates, priorities, and lists using Reminders.app
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - add reminder
  - create reminder
  - remind me
  - set reminder
  - new reminder
  - add to reminders
  - reminder for
  - remind me to
allowed_tools:
  - run_applescript
tags:
  - applescript
  - reminders
  - tasks
  - productivity
max_context_tokens: 1500
slash_commands:
  - applescript-reminders

---

# Reminders with AppleScript

## Overview

Use AppleScript to create and manage reminders in the macOS Reminders app. Supports due dates, priorities, notes, and multiple lists.

## Instructions

Reminders can include due dates, due times, priorities (0-9, where 0 is none and 1 is highest), and notes. Specify the list name to organize reminders.

## Example Scripts

### Create Simple Reminder

```applescript
tell application "Reminders"
    make new reminder with properties {name:"Buy groceries"}
end tell
return "Reminder created"
```

### Create Reminder in Specific List

```applescript
tell application "Reminders"
    tell list "Shopping"
        make new reminder with properties {name:"Pick up dry cleaning"}
    end tell
end tell
return "Reminder added to Shopping list"
```

### Create Reminder with Due Date

```applescript
tell application "Reminders"
    tell list "Work"
        make new reminder with properties {name:"Submit report", due date:date "January 15, 2025 at 5:00 PM"}
    end tell
end tell
return "Reminder created with due date"
```

### Create Reminder for Tomorrow

```applescript
set dueDate to (current date) + 1 * days
set hours of dueDate to 9
set minutes of dueDate to 0

tell application "Reminders"
    make new reminder with properties {name:"Morning standup", due date:dueDate}
end tell
return "Reminder set for tomorrow at 9 AM"
```

### Create Reminder with Priority

```applescript
tell application "Reminders"
    -- Priority: 0=none, 1=high, 5=medium, 9=low
    make new reminder with properties {name:"Urgent: Call client", priority:1}
end tell
return "High priority reminder created"
```

### Create Reminder with Notes

```applescript
tell application "Reminders"
    make new reminder with properties {name:"Prepare presentation", body:"Include Q3 sales data and customer feedback"}
end tell
```

### Create Flagged Reminder

```applescript
tell application "Reminders"
    make new reminder with properties {name:"Important task", flagged:true}
end tell
```

### List All Reminder Lists

```applescript
tell application "Reminders"
    set listNames to name of every list
    return listNames
end tell
```

### List All Reminders in a List

```applescript
tell application "Reminders"
    tell list "Reminders"
        set incompleteReminders to name of every reminder whose completed is false
        return incompleteReminders
    end tell
end tell
```

### List Today's Due Reminders

```applescript
set todayStart to current date
set hours of todayStart to 0
set minutes of todayStart to 0
set todayEnd to todayStart + 1 * days

tell application "Reminders"
    set todayReminders to ""
    repeat with reminderList in lists
        set dueToday to (every reminder of reminderList whose due date >= todayStart and due date < todayEnd and completed is false)
        repeat with r in dueToday
            set todayReminders to todayReminders & name of r & linefeed
        end repeat
    end repeat
    if todayReminders is "" then
        return "No reminders due today"
    else
        return todayReminders
    end if
end tell
```

### Create Multiple Reminders

```applescript
tell application "Reminders"
    tell list "Groceries"
        make new reminder with properties {name:"Milk"}
        make new reminder with properties {name:"Eggs"}
        make new reminder with properties {name:"Bread"}
    end tell
end tell
return "3 reminders added to Groceries list"
```

## Required Parameters

- **Reminder name**: What to be reminded about
- **Due date** (optional): When the reminder is due
- **List name** (optional): Which list to add to (uses default if not specified)

## Notes

- Priority levels: 0 (none), 1-4 (high), 5 (medium), 6-9 (low)
- Due dates include both date and time
- Reminders sync across devices via iCloud
- The default list is used if no list is specified
