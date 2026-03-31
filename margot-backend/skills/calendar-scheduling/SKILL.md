---
name: calendar-scheduling
description: Interacting with web-based calendar and scheduling interfaces including Google Calendar, Calendly, and booking systems
homepage:
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - schedule meeting
  - create event
  - book appointment
  - calendar
  - add to calendar
  - pick a time
  - scheduling link
  - calendly
domains: []
url_patterns:
  - /calendar**
  - /schedule**
  - /booking**
  - calendly.com/**
tags:
  - calendar
  - scheduling
  - booking
  - events
  - appointments
max_context_tokens: 1400
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_snapshot
  - browser_wait_for
  - browser_select_option
force_inject: false
available_only: false
slash_commands:
  - calendar-scheduling

---

# Calendar & Scheduling

## Google Calendar (Web)

### Creating an Event
1. Navigate to `calendar.google.com`
2. Click the "+ Create" button or click directly on a time slot in the calendar grid
3. If using the quick-add popup: type the event title, then click "More options" for full details
4. Fill in fields: Title, Date/Time, Location, Description, Guests
5. For date/time: click the date field to open the date picker, then select the time from the dropdown or type it directly
6. To add guests: click the "Add guests" field and type email addresses — press Enter after each one
7. Click "Save" to create the event

### Navigating Dates
- Use the left/right arrows near the month label to move between weeks/months
- Click "Today" to jump back to the current date
- Switch views (Day, Week, Month, Schedule) using the view selector in the top-right
- Click a specific date in the mini calendar on the left sidebar to jump to it

### Editing an Existing Event
1. Click on the event in the calendar grid
2. Click the pencil/edit icon in the popup
3. Modify the desired fields
4. Click "Save" — if the event is recurring, choose whether to edit this event, this and following, or all events

### Recurring Events
- In the event editor, click "Does not repeat" to open the recurrence dropdown
- Options: Daily, Weekly, Monthly, Annually, Every weekday, Custom
- Custom allows specific patterns (e.g., every 2 weeks on Monday and Wednesday)
- When editing/deleting recurring events, always confirm the scope (single, this and following, all)

## External Scheduling Tools (Calendly, Cal.com, etc.)

### Booking a Time Slot
1. Navigate to the scheduling link
2. Wait for the calendar widget to load — these are often embedded iframes or JavaScript-rendered components
3. Select an available date (available dates are usually highlighted or clickable; unavailable dates are grayed out)
4. After selecting a date, available time slots appear — click one
5. Fill in the required fields (Name, Email, sometimes Phone or custom questions)
6. Click "Confirm" / "Schedule" / "Book"
7. Wait for the confirmation page or message

### Common Scheduling UI Patterns
- **Month grid with available dates highlighted**: Click a highlighted date, then pick a time slot from a list
- **Week view with time blocks**: Click directly on an available time block
- **Timezone selector**: Usually at the bottom or top of the widget — confirm it matches the user's timezone before booking
- **Duration selector**: Some pages offer multiple meeting durations (15, 30, 60 min) — select before choosing a time

## Date Picker Interactions

Date pickers vary significantly across sites. Common patterns:

### Native HTML Date Input
- Click the date field — the browser's native date picker appears
- Navigate months with arrows, click the target date
- Alternatively, type the date directly in the field (format varies: MM/DD/YYYY, DD/MM/YYYY, YYYY-MM-DD)

### Custom JavaScript Date Pickers
- Click the date field to open the picker dropdown/modal
- Use month/year navigation arrows to reach the target month
- Click the target day number
- Some pickers have separate dropdowns for month and year — use those for jumping to distant dates
- If the picker is unresponsive to clicks, try typing the date directly into the input field as a fallback

### Time Pickers
- Dropdown selects: click the field, scroll to the desired time, click it
- Separate hour/minute fields: fill each independently
- AM/PM toggle: click to switch — verify the correct period is selected after setting the time
- 24-hour format: type the time directly (e.g., "14:30")

## Gotchas

- **Timezone mismatches**: Always verify the timezone displayed in the calendar/scheduling tool matches the user's expected timezone before confirming
- **Loading delays**: Calendar widgets (especially Calendly embeds) can take several seconds to render — wait for the interactive elements to appear
- **iFrame isolation**: Some scheduling widgets load inside iframes — you may need to interact with the iframe context
- **Recurring event scope**: When modifying recurring events, the "Edit this event / this and following / all" prompt is critical — choose carefully
- **Read-only calendars**: Some shared calendars are view-only — attempting to create events will fail silently or show an error
- **Stale availability**: On scheduling pages, available slots can become unavailable between loading and clicking — if a slot fails, refresh and try another
- **All-day events**: Toggle the "All day" checkbox; this changes the time fields to date-only fields

## Tips

- Before creating events, confirm: title, date, time, timezone, and any guests with the user
- After saving an event, verify it appears on the calendar by navigating to the expected date
- For scheduling links, always check the timezone selector first — it defaults to the visitor's browser timezone, which may not be correct
- If a date picker is difficult to interact with, try typing the date directly into the input field
- When booking through external tools, look for a confirmation email or confirmation page as verification
