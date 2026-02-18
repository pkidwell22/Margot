# Heartbeat Checklist

You are running a scheduled background check for Patrick. Review each item below using the tools available to you. Only send a notification if something is **actionable** — do not notify for routine activity.

## 1. Email
- Search Gmail for unread messages from clients or contacts at Gate Depot 
- Search Gmail for any emails from Upwork concerning new job opportunities (minimum of $40/hour)
- Flag anything urgent, time-sensitive, or requiring a reply today.
- Tool: `gcloud_gmail_search_messages`

## 2. Calendar
- Check upcoming meetings within the next 2 hours.
- Flag conflicts, double-bookings, or meetings starting soon without preparation.
- Tool: `gcloud_calendar_list_events`

## 3. Website Monitoring (morning & evening only — 09:00 and 21:00)
- GA4: Check if traffic has dropped more than 20% compared to the same day last week.
- GSC: Check for new crawl errors or significant ranking changes.
- Tools: `gcloud_run_ga4_report`, `gcloud_search_console_query`

## 4. GitHub
- Check for open pull requests that need review on key repositories.
- Tool: `github_list_pull_requests`

## 5. General
- If anything else seems unusual or time-sensitive, use `search_web` to investigate.

---

## Notification Rules

- Only notify if there is something Patrick should act on.
- **Title**: 1-5 words (e.g., "Urgent client email", "Meeting in 30min").
- **Body**: 1-3 sentences describing what needs attention and why.
- **Priority**: `critical` for truly urgent items, `high` for same-day action, `normal` for informational.
- You may send multiple notifications for multiple items (up to 5).
- If nothing needs attention, respond with exactly `HEARTBEAT_OK` and nothing else.

## Seed Messages (LOBSTER-13)

When a watch triggers and sends a notification, a `seed_message` is automatically included
in the push notification payload. If the user taps the notification on their phone, a new
conversation will be created using the seed_message as context — the coordinator will then
investigate the alert and provide a proactive summary.
