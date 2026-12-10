"""Connect Google Calendar, read upcoming events and create events.

Uses the shared Google OAuth client (`mail.google`) with the `calendar.events` scope and its own
callback. Events are read live and never stored, so there is less personal data to protect.
"""

import secrets
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

import httpx
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from ai_gateway.crypto import decrypt, encrypt
from audit.services import record
from mail import google
from mail.errors import MailProviderError, NeedsReconnect
from workspaces.models import Workspace
from workspaces.services import membership_for

from .models import CalendarAccount

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
API = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
SESSION_KEY = "calendar_connect"
STATE_TTL = 600
MAX_ACCOUNTS = 3  # per user and workspace; calendars are free to read, so a small fixed cap


class CalendarError(Exception):
    """Shown to the user."""


@dataclass(frozen=True)
class Event:
    id: str
    account: str
    title: str
    start: str
    end: str
    all_day: bool
    location: str
    link: str


def accounts_for(workspace: Workspace, user):
    return CalendarAccount.objects.for_workspace(workspace).filter(user=user)


# --- connect ---------------------------------------------------------------------------------


def start_connect(request, workspace: Workspace) -> str:
    if not google.configured():
        raise CalendarError("Google Calendar is not set up on this server yet.")
    if accounts_for(workspace, request.user).count() >= MAX_ACCOUNTS:
        raise CalendarError(f"You can connect up to {MAX_ACCOUNTS} calendars.")
    verifier, challenge = google.new_pkce()
    state = secrets.token_urlsafe(32)
    request.session[SESSION_KEY] = {
        "state": state,
        "verifier": verifier,
        "workspace_id": str(workspace.pk),
        "created": int(time.time()),
    }
    return google.authorize_url(
        state=state,
        challenge=challenge,
        login_hint=request.user.email,
        scopes=SCOPES,
        redirect_uri=settings.GOOGLE_CALENDAR_REDIRECT_URI,
    )


def finish_connect(request, *, state: str, code: str) -> CalendarAccount:
    pending = request.session.pop(SESSION_KEY, None)
    if (
        not pending
        or not state
        or not secrets.compare_digest(str(pending.get("state", "")), state)
        or time.time() - int(pending.get("created", 0)) > STATE_TTL
    ):
        raise CalendarError("This connection link has expired. Please try again.")
    membership = membership_for(request.user, pending["workspace_id"])
    if membership is None:
        raise CalendarError("You are no longer a member of that workspace.")
    workspace = membership.workspace
    token = google.exchange_code(
        code,
        pending["verifier"],
        scopes=SCOPES,
        redirect_uri=settings.GOOGLE_CALENDAR_REDIRECT_URI,
        refused="Please allow access to your calendar events to connect Google Calendar.",
    )
    email = _calendar_email(token["access_token"])
    with transaction.atomic():
        account, _ = CalendarAccount.objects.update_or_create(
            workspace=workspace,
            user=request.user,
            provider=CalendarAccount.Provider.GOOGLE,
            email=email,
            defaults={
                "refresh_token_encrypted": encrypt(token["refresh_token"]),
                "access_token_encrypted": encrypt(token["access_token"]),
                "access_token_expires_at": timezone.now()
                + timedelta(seconds=int(token.get("expires_in", 3600)) - 60),
                "scopes": str(token.get("scope", ""))[:500],
                "status": CalendarAccount.Status.ACTIVE,
                "last_error": "",
            },
        )
    record("calendar.connected", request=request, workspace=workspace, account=str(account.pk))
    return account


def disconnect(account: CalendarAccount, *, request=None) -> None:
    refresh = decrypt(account.refresh_token_encrypted)
    workspace, pk = account.workspace, str(account.pk)
    account.delete()
    google.revoke(refresh)
    record("calendar.disconnected", request=request, workspace=workspace, account=pk)


# --- calls -----------------------------------------------------------------------------------


def _request(method: str, url: str, token: str, **kwargs) -> httpx.Response:
    try:
        with google.http_client() as client:
            return client.request(
                method, url, headers={"Authorization": f"Bearer {token}"}, **kwargs
            )
    except httpx.HTTPError as exc:
        raise MailProviderError("Google Calendar did not answer. Please try again.") from exc


def _calendar_email(token: str) -> str:
    """The primary calendar's id is the account's address (no extra scope needed)."""
    res = _request(
        "GET",
        "https://www.googleapis.com/calendar/v3/calendars/primary",
        token,
    )
    email = res.json().get("id") if res.status_code == 200 else None
    if not email or "@" not in str(email):
        raise CalendarError("Could not read the calendar's address.")
    return str(email).lower()


def _call(account: CalendarAccount, method: str, url: str, **kwargs) -> dict:
    try:
        token = google.access_token(account)
        res = _request(method, url, token, **kwargs)
    except NeedsReconnect as exc:
        account.status, account.last_error = CalendarAccount.Status.NEEDS_RECONNECT, str(exc)[:200]
        account.save(update_fields=["status", "last_error", "updated_at"])
        raise CalendarError(str(exc)) from exc
    except MailProviderError as exc:
        raise CalendarError(str(exc)) from exc
    if res.status_code == 401:
        account.status = CalendarAccount.Status.NEEDS_RECONNECT
        account.save(update_fields=["status", "updated_at"])
        raise CalendarError("Google Calendar access was removed. Please connect it again.")
    if res.status_code not in (200, 201):
        raise CalendarError(f"Google Calendar answered with an error ({res.status_code}).")
    return res.json()


def _when(value: dict) -> tuple[str, bool]:
    if value.get("dateTime"):
        return str(value["dateTime"]), False
    return str(value.get("date", "")), True


def _safe_link(url: str) -> str:
    # Only links back to Google Calendar are shown, never an arbitrary URL from event data.
    return url if url.startswith("https://www.google.com/calendar/") else ""


def _event(account: CalendarAccount, item: dict) -> Event:
    start, all_day = _when(item.get("start") or {})
    end, _ = _when(item.get("end") or {})
    return Event(
        id=str(item.get("id", ""))[:200],
        account=str(account.pk),
        title=str(item.get("summary") or "(no title)")[:300],
        start=start,
        end=end,
        all_day=all_day,
        location=str(item.get("location") or "")[:300],
        link=_safe_link(str(item.get("htmlLink") or "")),
    )


def _sort_key(event: Event) -> datetime:
    # Mixed offsets and all-day dates cannot be compared as text, so compare real times.
    value = parse_datetime(event.start) if not event.all_day else None
    if value is None:
        try:
            value = datetime.fromisoformat(f"{event.start}T00:00:00+00:00")
        except ValueError:
            return datetime.max.replace(tzinfo=UTC)
    return value if not timezone.is_naive(value) else value.replace(tzinfo=UTC)


def upcoming(
    workspace: Workspace, user, *, days: int | None = None
) -> tuple[list[Event], list[str]]:
    """Events from now until `days` ahead across the user's calendars, soonest first.

    Returns the events and a list of short per-calendar problems (so one broken calendar does
    not hide the others).
    """
    days = max(1, min(days or settings.CALENDAR_DAYS_AHEAD, 31))
    now = timezone.now()
    params = {
        "timeMin": now.isoformat(),
        "timeMax": (now + timedelta(days=days)).isoformat(),
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": 50,
    }
    events: list[Event] = []
    problems: list[str] = []
    for account in accounts_for(workspace, user).filter(status=CalendarAccount.Status.ACTIVE):
        try:
            body = _call(account, "GET", API, params=params)
        except CalendarError as exc:
            problems.append(f"{account.email}: {exc}")
            continue
        events += [_event(account, item) for item in body.get("items") or []]
    events.sort(key=_sort_key)
    return events, problems


def parse_when(raw: str, field: str) -> datetime:
    value = parse_datetime(raw.strip()) if raw else None
    if value is None:
        raise CalendarError(f"'{field}' must be a date and time, e.g. 2026-12-11T10:00+06:00.")
    if timezone.is_naive(value):
        raise CalendarError(f"'{field}' must include a timezone offset, e.g. +06:00.")
    return value


def create_event(
    account: CalendarAccount,
    *,
    title: str,
    start: datetime,
    end: datetime,
    description: str = "",
    location: str = "",
) -> Event:
    if end <= start:
        raise CalendarError("The event must end after it starts.")
    if end - start > timedelta(days=14):
        raise CalendarError("An event can last at most 14 days.")
    body = {
        "summary": title[:300],
        "description": description[:2000],
        "location": location[:300],
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": end.isoformat()},
    }
    item = _call(account, "POST", API, json=body)
    record("calendar.event.created", actor=account.user, workspace=account.workspace)
    return _event(account, item)


def first_account(workspace: Workspace, user) -> CalendarAccount:
    account = accounts_for(workspace, user).filter(status=CalendarAccount.Status.ACTIVE).first()
    if account is None:
        raise CalendarError("No calendar is connected. Connect Google Calendar first.")
    return account


def as_dict(event: Event) -> dict:
    return asdict(event)
