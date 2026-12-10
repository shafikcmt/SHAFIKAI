# 0011 — Google Calendar

Status: Accepted (2026-12-10)

## Context
The PA needs to know the user's day and be able to put things in their calendar.

## Decision
1. New `calendars` app. `CalendarAccount` holds encrypted Google tokens per user and workspace,
   private to that user (teammates and other workspaces get 404).
2. It reuses the Gmail Google OAuth client (`mail.google`), with the single scope
   `calendar.events` and its own callback (`GOOGLE_CALENDAR_REDIRECT_URI`). The connect is refused
   unless that scope is granted. Disconnect revokes the token.
3. Events are read live (`singleEvents`, next `CALENDAR_DAYS_AHEAD` days, at most 50 per
   calendar) and never stored. One broken calendar is reported without hiding the others; a 401
   marks it as needing reconnect. Event links are shown only when they point to Google Calendar.
4. The user adds events directly from the Calendar page. The assistant has `list_events` (read)
   and `create_event` (write): a write only creates an Approval and runs after the user approves.
   Times must carry a timezone offset; events must end after they start and last at most 14 days.

## Consequences
- The owner adds the calendar callback URI to the existing Google OAuth client; `calendar.events`
  is a sensitive scope, covered by the same Google verification as Gmail.
- Microsoft calendar follows with the Outlook connection later.
