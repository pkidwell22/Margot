"""Google Calendar MCP tools for calendar and event operations."""

import logging
from typing import List, Dict, Optional, Any
from datetime import datetime, timedelta

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials

logger = logging.getLogger(__name__)


class CalendarTools:
    """Google Calendar API tools for MCP server."""

    def __init__(self, credentials: Credentials):
        """
        Initialize Calendar service with credentials.

        Args:
            credentials: Google OAuth2 credentials
        """
        self.service = build('calendar', 'v3', credentials=credentials)
        self.calendars = self.service.calendars()
        self.calendar_list = self.service.calendarList()
        self.events = self.service.events()
        self.freebusy = self.service.freebusy()
        self.colors = self.service.colors()
        self.settings = self.service.settings()
        logger.info("CalendarTools initialized")

    # ========================================
    # Helper Methods
    # ========================================

    def _format_datetime(self, dt: datetime) -> str:
        """Convert datetime to RFC3339 format."""
        if dt.tzinfo is None:
            return dt.isoformat() + 'Z'
        return dt.isoformat()

    def _get_now_rfc3339(self) -> str:
        """Get current time in RFC3339 format."""
        return datetime.utcnow().isoformat() + 'Z'

    # ========================================
    # Calendar Management
    # ========================================

    def list_calendars(
        self,
        show_deleted: bool = False,
        show_hidden: bool = False
    ) -> Dict[str, Any]:
        """
        List user's calendars.

        Args:
            show_deleted: Include deleted calendars
            show_hidden: Include hidden calendars

        Returns:
            Dict with calendars list and count
        """
        try:
            result = self.calendar_list.list(
                showDeleted=show_deleted,
                showHidden=show_hidden
            ).execute()

            calendars = result.get('items', [])

            logger.info(f"Listed {len(calendars)} calendars")

            return {
                "calendars": calendars,
                "count": len(calendars)
            }

        except HttpError as e:
            logger.error(f"Failed to list calendars: {e}")
            raise

    def get_primary_calendar(self) -> Dict[str, Any]:
        """
        Get primary calendar details.

        Returns:
            Primary calendar resource
        """
        try:
            result = self.calendar_list.get(calendarId='primary').execute()
            logger.info(f"Got primary calendar: {result.get('summary', 'Unknown')}")
            return result

        except HttpError as e:
            logger.error(f"Failed to get primary calendar: {e}")
            raise

    def get_calendar(
        self,
        calendar_id: str
    ) -> Dict[str, Any]:
        """
        Get specific calendar details.

        Args:
            calendar_id: Calendar ID

        Returns:
            Calendar resource
        """
        try:
            result = self.calendar_list.get(calendarId=calendar_id).execute()
            logger.info(f"Got calendar: {result.get('summary', 'Unknown')}")
            return result

        except HttpError as e:
            logger.error(f"Failed to get calendar {calendar_id}: {e}")
            raise

    # ========================================
    # Event Listing & Reading
    # ========================================

    def list_events(
        self,
        calendar_id: str = 'primary',
        time_min: Optional[str] = None,
        time_max: Optional[str] = None,
        max_results: int = 10,
        order_by: str = 'startTime',
        single_events: bool = True,
        show_deleted: bool = False,
        q: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        List events in date range.

        Args:
            calendar_id: Calendar ID (default: 'primary')
            time_min: Lower bound (RFC3339), e.g. '2025-01-20T00:00:00Z'
            time_max: Upper bound (RFC3339)
            max_results: Max events to return (1-2500)
            order_by: Sort order ('startTime' or 'updated')
            single_events: Expand recurring events into instances
            show_deleted: Include deleted events
            q: Free text search query

        Returns:
            Dict with events list, count, and pagination info
        """
        try:
            # Default to now if no time_min specified
            if time_min is None:
                time_min = self._get_now_rfc3339()

            params = {
                'calendarId': calendar_id,
                'timeMin': time_min,
                'maxResults': max_results,
                'singleEvents': single_events,
                'showDeleted': show_deleted,
            }

            if time_max:
                params['timeMax'] = time_max

            # orderBy only works with singleEvents=True
            if single_events:
                params['orderBy'] = order_by

            if q:
                params['q'] = q

            result = self.events.list(**params).execute()

            events = result.get('items', [])

            logger.info(f"Listed {len(events)} events from {calendar_id}")

            return {
                "events": events,
                "count": len(events),
                "next_page_token": result.get('nextPageToken'),
                "calendar_id": calendar_id
            }

        except HttpError as e:
            logger.error(f"Failed to list events: {e}")
            raise

    def get_event(
        self,
        event_id: str,
        calendar_id: str = 'primary'
    ) -> Dict[str, Any]:
        """
        Get specific event.

        Args:
            event_id: Event ID
            calendar_id: Calendar ID (default: 'primary')

        Returns:
            Event resource with full details
        """
        try:
            result = self.events.get(
                calendarId=calendar_id,
                eventId=event_id
            ).execute()

            logger.info(f"Got event: {result.get('summary', 'Unknown')}")

            return result

        except HttpError as e:
            logger.error(f"Failed to get event {event_id}: {e}")
            raise

    def search_events(
        self,
        query: str,
        calendar_id: str = 'primary',
        time_min: Optional[str] = None,
        time_max: Optional[str] = None,
        max_results: int = 25
    ) -> Dict[str, Any]:
        """
        Search events by text.

        Args:
            query: Text search query
            calendar_id: Calendar ID (default: 'primary')
            time_min: Lower bound (RFC3339)
            time_max: Upper bound (RFC3339)
            max_results: Max results (1-2500)

        Returns:
            Dict with matching events, count, and query
        """
        try:
            params = {
                'calendarId': calendar_id,
                'q': query,
                'maxResults': max_results,
                'singleEvents': True,
                'orderBy': 'startTime'
            }

            if time_min:
                params['timeMin'] = time_min
            else:
                # Default to searching from now
                params['timeMin'] = self._get_now_rfc3339()

            if time_max:
                params['timeMax'] = time_max

            result = self.events.list(**params).execute()

            events = result.get('items', [])

            logger.info(f"Found {len(events)} events matching '{query}'")

            return {
                "events": events,
                "count": len(events),
                "query": query
            }

        except HttpError as e:
            logger.error(f"Failed to search events: {e}")
            raise

    # ========================================
    # Event Creation
    # ========================================

    def create_event(
        self,
        summary: str,
        start: str,
        end: str,
        calendar_id: str = 'primary',
        description: Optional[str] = None,
        location: Optional[str] = None,
        attendees: Optional[List[str]] = None,
        all_day: bool = False,
        timezone: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create calendar event.

        Args:
            summary: Event title (required)
            start: Start datetime (RFC3339) or date (YYYY-MM-DD for all-day)
            end: End datetime (RFC3339) or date
            calendar_id: Calendar ID (default: 'primary')
            description: Event description
            location: Event location
            attendees: List of attendee emails
            all_day: Whether this is an all-day event
            timezone: Timezone for the event (e.g., 'America/Los_Angeles')

        Returns:
            Created event resource
        """
        try:
            event = {
                'summary': summary,
            }

            if description:
                event['description'] = description

            if location:
                event['location'] = location

            # Handle all-day vs timed events
            if all_day:
                event['start'] = {'date': start}
                event['end'] = {'date': end}
            else:
                event['start'] = {'dateTime': start}
                event['end'] = {'dateTime': end}
                if timezone:
                    event['start']['timeZone'] = timezone
                    event['end']['timeZone'] = timezone

            # Add attendees if specified
            if attendees:
                event['attendees'] = [{'email': email} for email in attendees]

            result = self.events.insert(
                calendarId=calendar_id,
                body=event
            ).execute()

            logger.info(f"Created event: {result.get('summary')} (ID: {result.get('id')})")

            return result

        except HttpError as e:
            logger.error(f"Failed to create event: {e}")
            raise

    def quick_add_event(
        self,
        text: str,
        calendar_id: str = 'primary'
    ) -> Dict[str, Any]:
        """
        Create event from natural language.

        Args:
            text: Natural language description
                  Examples:
                  - "Lunch with John tomorrow at noon"
                  - "Team meeting next Tuesday 2-3pm"
                  - "Dentist appointment on Jan 25 at 9am"
            calendar_id: Calendar ID (default: 'primary')

        Returns:
            Created event resource
        """
        try:
            result = self.events.quickAdd(
                calendarId=calendar_id,
                text=text
            ).execute()

            logger.info(f"Quick added event: {result.get('summary')} (ID: {result.get('id')})")

            return result

        except HttpError as e:
            logger.error(f"Failed to quick add event: {e}")
            raise

    # ========================================
    # Event Management
    # ========================================

    def update_event(
        self,
        event_id: str,
        calendar_id: str = 'primary',
        summary: Optional[str] = None,
        start: Optional[str] = None,
        end: Optional[str] = None,
        description: Optional[str] = None,
        location: Optional[str] = None,
        attendees: Optional[List[str]] = None,
        all_day: Optional[bool] = None
    ) -> Dict[str, Any]:
        """
        Update existing event.

        Args:
            event_id: Event ID (required)
            calendar_id: Calendar ID (default: 'primary')
            summary: New event title
            start: New start datetime (RFC3339) or date
            end: New end datetime (RFC3339) or date
            description: New description (pass empty string to clear)
            location: New location (pass empty string to clear)
            attendees: New attendee list (replaces existing)
            all_day: Change to/from all-day event

        Returns:
            Updated event resource
        """
        try:
            # Get current event
            event = self.events.get(
                calendarId=calendar_id,
                eventId=event_id
            ).execute()

            # Update only specified fields
            if summary is not None:
                event['summary'] = summary

            if description is not None:
                event['description'] = description

            if location is not None:
                event['location'] = location

            if start is not None or end is not None or all_day is not None:
                # Determine if this is/should be an all-day event
                is_all_day = all_day if all_day is not None else 'date' in event.get('start', {})

                if is_all_day:
                    if start is not None:
                        event['start'] = {'date': start}
                    if end is not None:
                        event['end'] = {'date': end}
                else:
                    if start is not None:
                        event['start'] = {'dateTime': start}
                    if end is not None:
                        event['end'] = {'dateTime': end}

            if attendees is not None:
                event['attendees'] = [{'email': email} for email in attendees]

            # Update event
            result = self.events.update(
                calendarId=calendar_id,
                eventId=event_id,
                body=event
            ).execute()

            logger.info(f"Updated event: {result.get('summary')} (ID: {event_id})")

            return result

        except HttpError as e:
            logger.error(f"Failed to update event {event_id}: {e}")
            raise

    def delete_event(
        self,
        event_id: str,
        calendar_id: str = 'primary',
        send_notifications: bool = True
    ) -> Dict[str, Any]:
        """
        Delete calendar event.

        Args:
            event_id: Event ID (required)
            calendar_id: Calendar ID (default: 'primary')
            send_notifications: Send cancellation emails to attendees

        Returns:
            Success confirmation
        """
        try:
            self.events.delete(
                calendarId=calendar_id,
                eventId=event_id,
                sendNotifications=send_notifications
            ).execute()

            logger.info(f"Deleted event: {event_id}")

            return {
                "success": True,
                "event_id": event_id,
                "message": f"Event {event_id} deleted successfully"
            }

        except HttpError as e:
            logger.error(f"Failed to delete event {event_id}: {e}")
            raise

    # ========================================
    # Recurring Events
    # ========================================

    def create_recurring_event(
        self,
        summary: str,
        start: str,
        end: str,
        recurrence_rule: str,
        calendar_id: str = 'primary',
        description: Optional[str] = None,
        location: Optional[str] = None,
        attendees: Optional[List[str]] = None,
        count: Optional[int] = None,
        until: Optional[str] = None,
        timezone: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create recurring event.

        Args:
            summary: Event title
            start: Start datetime (first occurrence, RFC3339)
            end: End datetime (first occurrence, RFC3339)
            recurrence_rule: Recurrence pattern:
                            - "DAILY" (every day)
                            - "WEEKLY" (every week, same day)
                            - "MONTHLY" (every month, same date)
                            - "YEARLY" (every year)
                            - Custom RRULE string (e.g., "RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR")
            calendar_id: Calendar ID (default: 'primary')
            description: Event description
            location: Event location
            attendees: List of attendee emails
            count: Number of occurrences (optional)
            until: End date for recurrence (YYYYMMDD format)
            timezone: Timezone for the event

        Returns:
            Created recurring event resource

        Example:
            # Weekly meeting for 10 weeks
            create_recurring_event(
                summary="Weekly Standup",
                start="2025-01-20T10:00:00-05:00",
                end="2025-01-20T10:30:00-05:00",
                recurrence_rule="WEEKLY",
                count=10
            )

            # Daily standup until end of month
            create_recurring_event(
                summary="Daily Standup",
                start="2025-01-20T09:00:00-05:00",
                end="2025-01-20T09:15:00-05:00",
                recurrence_rule="DAILY",
                until="20250131"
            )
        """
        try:
            # Build RRULE
            if recurrence_rule.upper() in ['DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY']:
                rrule = f"RRULE:FREQ={recurrence_rule.upper()}"
                if count:
                    rrule += f";COUNT={count}"
                elif until:
                    rrule += f";UNTIL={until}"
            else:
                # Custom RRULE - ensure it starts with RRULE:
                rrule = recurrence_rule if recurrence_rule.startswith('RRULE:') else f"RRULE:{recurrence_rule}"

            event = {
                'summary': summary,
                'recurrence': [rrule],
            }

            if description:
                event['description'] = description

            if location:
                event['location'] = location

            # Set start/end with timezone
            event['start'] = {'dateTime': start}
            event['end'] = {'dateTime': end}
            if timezone:
                event['start']['timeZone'] = timezone
                event['end']['timeZone'] = timezone

            # Add attendees if specified
            if attendees:
                event['attendees'] = [{'email': email} for email in attendees]

            result = self.events.insert(
                calendarId=calendar_id,
                body=event
            ).execute()

            logger.info(f"Created recurring event: {result.get('summary')} (ID: {result.get('id')})")

            return result

        except HttpError as e:
            logger.error(f"Failed to create recurring event: {e}")
            raise

    def list_recurring_instances(
        self,
        event_id: str,
        calendar_id: str = 'primary',
        time_min: Optional[str] = None,
        time_max: Optional[str] = None,
        max_results: int = 10
    ) -> Dict[str, Any]:
        """
        List instances of recurring event.

        Args:
            event_id: Recurring event ID
            calendar_id: Calendar ID (default: 'primary')
            time_min: Lower bound (RFC3339)
            time_max: Upper bound (RFC3339)
            max_results: Max instances (1-2500)

        Returns:
            Dict with instances list, count, and recurring event ID
        """
        try:
            params = {
                'calendarId': calendar_id,
                'eventId': event_id,
                'maxResults': max_results,
            }

            if time_min:
                params['timeMin'] = time_min
            if time_max:
                params['timeMax'] = time_max

            result = self.events.instances(**params).execute()

            instances = result.get('items', [])

            logger.info(f"Listed {len(instances)} instances for event {event_id}")

            return {
                "instances": instances,
                "count": len(instances),
                "recurring_event_id": event_id,
                "next_page_token": result.get('nextPageToken')
            }

        except HttpError as e:
            logger.error(f"Failed to list recurring instances: {e}")
            raise

    # ========================================
    # Availability / Free-Busy
    # ========================================

    def check_freebusy(
        self,
        time_min: str,
        time_max: str,
        calendar_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Check free/busy status for calendars.

        Args:
            time_min: Start time (RFC3339)
            time_max: End time (RFC3339)
            calendar_ids: List of calendar IDs to check (default: ['primary'])

        Returns:
            Dict with calendars and their busy periods
        """
        try:
            if calendar_ids is None:
                calendar_ids = ['primary']

            body = {
                'timeMin': time_min,
                'timeMax': time_max,
                'items': [{'id': cal_id} for cal_id in calendar_ids]
            }

            result = self.freebusy.query(body=body).execute()

            calendars = result.get('calendars', {})

            # Format response
            formatted = {}
            for cal_id, data in calendars.items():
                busy_periods = data.get('busy', [])
                formatted[cal_id] = {
                    "busy": busy_periods,
                    "busy_count": len(busy_periods)
                }

            logger.info(f"Checked freebusy for {len(calendar_ids)} calendar(s)")

            return {
                "calendars": formatted,
                "time_min": time_min,
                "time_max": time_max
            }

        except HttpError as e:
            logger.error(f"Failed to check freebusy: {e}")
            raise

    def find_available_slots(
        self,
        time_min: str,
        time_max: str,
        duration_minutes: int = 60,
        calendar_id: str = 'primary',
        working_hours_start: int = 9,
        working_hours_end: int = 17
    ) -> Dict[str, Any]:
        """
        Find available time slots in date range.

        Args:
            time_min: Start of search range (RFC3339)
            time_max: End of search range (RFC3339)
            duration_minutes: Required slot duration (default: 60)
            calendar_id: Calendar ID to check (default: 'primary')
            working_hours_start: Start of working hours (24h, default: 9)
            working_hours_end: End of working hours (24h, default: 17)

        Returns:
            Dict with available slots list and count
        """
        try:
            from datetime import datetime, timedelta
            import re

            # Get busy periods
            freebusy_result = self.check_freebusy(
                time_min=time_min,
                time_max=time_max,
                calendar_ids=[calendar_id]
            )

            busy_periods = freebusy_result.get('calendars', {}).get(calendar_id, {}).get('busy', [])

            # Parse time range
            def parse_datetime(dt_str: str) -> datetime:
                # Handle RFC3339 format with timezone
                # Remove timezone for simple comparison
                dt_str = re.sub(r'[+-]\d{2}:\d{2}$', '', dt_str)
                dt_str = dt_str.replace('Z', '')
                return datetime.fromisoformat(dt_str)

            start_dt = parse_datetime(time_min)
            end_dt = parse_datetime(time_max)

            # Parse busy periods
            busy_ranges = []
            for period in busy_periods:
                busy_start = parse_datetime(period['start'])
                busy_end = parse_datetime(period['end'])
                busy_ranges.append((busy_start, busy_end))

            # Generate available slots
            available_slots = []
            current_date = start_dt.date()
            end_date = end_dt.date()

            while current_date <= end_date:
                # Working hours for this day
                day_start = datetime.combine(current_date, datetime.min.time().replace(hour=working_hours_start))
                day_end = datetime.combine(current_date, datetime.min.time().replace(hour=working_hours_end))

                # Clip to search range
                if day_start < start_dt:
                    day_start = start_dt
                if day_end > end_dt:
                    day_end = end_dt

                # Find slots in this day
                slot_start = day_start
                while slot_start + timedelta(minutes=duration_minutes) <= day_end:
                    slot_end = slot_start + timedelta(minutes=duration_minutes)

                    # Check if slot overlaps with any busy period
                    is_available = True
                    for busy_start, busy_end in busy_ranges:
                        if slot_start < busy_end and slot_end > busy_start:
                            is_available = False
                            # Jump to end of busy period
                            slot_start = busy_end
                            break

                    if is_available:
                        available_slots.append({
                            "start": slot_start.isoformat(),
                            "end": slot_end.isoformat(),
                            "duration_minutes": duration_minutes
                        })
                        slot_start = slot_end
                    # If not available, slot_start was already updated

                current_date += timedelta(days=1)

            logger.info(f"Found {len(available_slots)} available slots")

            return {
                "available_slots": available_slots,
                "count": len(available_slots),
                "duration_minutes": duration_minutes,
                "working_hours": f"{working_hours_start}:00 - {working_hours_end}:00"
            }

        except HttpError as e:
            logger.error(f"Failed to find available slots: {e}")
            raise
        except Exception as e:
            logger.error(f"Error finding available slots: {e}")
            raise
