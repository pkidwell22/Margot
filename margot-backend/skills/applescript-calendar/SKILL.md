---
name: applescript-calendar
description: Create and manage calendar events using Calendar.app
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - add event
  - create event
  - schedule event
  - add to calendar
  - calendar event
  - new meeting
  - schedule meeting
  - add appointment
allowed_tools:
  - run_applescript
tags:
  - applescript
  - calendar
  - events
  - scheduling
max_context_tokens: 1500
slash_commands:
  - applescript-calendar

---

# Calendar Events with AppleScript

## Overview

Use AppleScript to create, read, and manage events in the macOS Calendar app. Works with local calendars and synced calendars (iCloud, Google, etc.).

## Instructions

Dates must be constructed as AppleScript date objects. Specify the calendar name if not using the default. Always confirm event details with the user.

## Example Scripts

### Create Simple Event

```applescript
tell application "Calendar"
    tell calendar "Home"
        make new event with properties {summary:"Team Meeting", start date:date "January 15, 2025 at 2:00 PM", end date:date "January 15, 2025 at 3:00 PM"}
    end tell
end tell
return "Event created"
```

### Create Event with Location and Notes

```applescript
tell application "Calendar"
    tell calendar "Work"
        make new event with properties {summary:"Client Call", start date:date "January 20, 2025 at 10:00 AM", end date:date "January 20, 2025 at 11:00 AM", location:"Zoom", description:"Quarterly review call with client"}
    end tell
end tell
return "Event created with location and notes"
```

### Create All-Day Event

```applescript
tell application "Calendar"
    tell calendar "Home"
        make new event with properties {summary:"Vacation Day", start date:date "February 1, 2025", allday event:true}
    end tell
end tell
```

### Create Event Tomorrow at Specific Time

```applescript
set eventDate to (current date) + 1 * days
set hours of eventDate to 14
set minutes of eventDate to 0
set seconds of eventDate to 0
set endDate to eventDate + 1 * hours

tell application "Calendar"
    tell calendar "Home"
        make new event with properties {summary:"Follow-up Call", start date:eventDate, end date:endDate}
    end tell
end tell
return "Event created for tomorrow at 2 PM"
```

### Create Recurring Event

```applescript
tell application "Calendar"
    tell calendar "Work"
        set newEvent to make new event with properties {summary:"Weekly Standup", start date:date "January 6, 2025 at 9:00 AM", end date:date "January 6, 2025 at 9:30 AM"}
        set recurrence of newEvent to "FREQ=WEEKLY;BYDAY=MO"
    end tell
end tell
```

### List Today's Events

```applescript
set todayStart to current date
set hours of todayStart to 0
set minutes of todayStart to 0
set seconds of todayStart to 0
set todayEnd to todayStart + 1 * days

tell application "Calendar"
    set eventList to ""
    repeat with cal in calendars
        set todayEvents to (every event of cal whose start date >= todayStart and start date < todayEnd)
        repeat with evt in todayEvents
            set eventList to eventList & summary of evt & " at " & start date of evt & linefeed
        end repeat
    end repeat
    if eventList is "" then
        return "No events today"
    else
        return eventList
    end if
end tell
```

### List All Calendars

```applescript
tell application "Calendar"
    set calNames to name of every calendar
    return calNames
end tell
```

### Delete an Event

```applescript
tell application "Calendar"
    tell calendar "Home"
        set targetEvents to (every event whose summary is "Test Event")
        repeat with evt in targetEvents
            delete evt
        end repeat
    end tell
end tell
return "Event deleted"
```

## Required Parameters

- **Event title**: The summary/name of the event
- **Start date/time**: When the event begins
- **End date/time**: When the event ends (or duration)
- **Calendar name** (optional): Which calendar to add to (default used if not specified)

## Notes

- Date format: "Month Day, Year at Hour:Minute AM/PM"
- For all-day events, only specify the date without time
- Recurrence uses iCalendar RRULE format
- The user's default calendar is used if no calendar is specified
- Calendar app must have permission to access calendars
