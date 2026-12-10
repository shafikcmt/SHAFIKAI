# Shared fixtures come from test_mail; pytest injects them by name.
# ruff: noqa: F811
import json
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from agents.models import Approval
from agents.services import decide
from agents.tools import TOOLS, ToolContext, ToolError
from ai_gateway.crypto import decrypt
from calendars import services
from calendars.models import CalendarAccount
from workspaces.models import Membership, Role

from .test_mail import alice, client, google_setup, ws  # noqa: F401

pytestmark = pytest.mark.django_db
CAL_SCOPE = "https://www.googleapis.com/auth/calendar.events"


def iso(hours: int) -> str:
    return (timezone.now() + timedelta(hours=hours)).replace(microsecond=0).isoformat()


@pytest.fixture
def gcal(monkeypatch, settings):
    settings.GOOGLE_CALENDAR_REDIRECT_URI = "https://app.example.test/api/calendar/google/callback/"
    state: dict = {
        "requests": [],
        "created": [],
        "granted": CAL_SCOPE,
        "events": [
            {
                "id": "e1",
                "summary": "Buyer meeting",
                "start": {"dateTime": iso(3)},
                "end": {"dateTime": iso(4)},
                "location": "Office",
                "htmlLink": "https://www.google.com/calendar/event?eid=e1",
            },
            {
                "id": "e2",
                "summary": "Holiday",
                "start": {"date": (timezone.now() + timedelta(days=6)).date().isoformat()},
                "end": {"date": (timezone.now() + timedelta(days=7)).date().isoformat()},
                "htmlLink": "javascript:alert(1)",
            },
        ],
        "list_status": 200,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        url = request.url
        if url.host == "oauth2.googleapis.com" and url.path == "/token":
            return httpx.Response(
                200,
                json={
                    "access_token": "ya29.cal",
                    "refresh_token": "1//cal-refresh",
                    "expires_in": 3599,
                    "scope": state["granted"],
                },
            )
        if url.path == "/revoke":
            return httpx.Response(200)
        if url.path == "/calendar/v3/calendars/primary":
            return httpx.Response(200, json={"id": "Alice@Gmail.com"})
        if url.path == "/calendar/v3/calendars/primary/events":
            if request.method == "POST":
                body = json.loads(request.content)
                state["created"].append(body)
                return httpx.Response(200, json={"id": "new", **body})
            if state["list_status"] != 200:
                return httpx.Response(state["list_status"], json={})
            return httpx.Response(200, json={"items": state["events"]})
        return httpx.Response(404, json={})

    monkeypatch.setattr(
        "mail.google.http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )
    return state


def connect(client, ws) -> CalendarAccount:
    res = client.post(f"/api/workspaces/{ws.id}/calendar/connect/")
    assert res.status_code == 200, res.content
    query = parse_qs(urlparse(res.json()["url"]).query)
    assert query["scope"] == [CAL_SCOPE]
    assert query["redirect_uri"] == ["https://app.example.test/api/calendar/google/callback/"]
    back = client.get("/api/calendar/google/callback/", {"state": query["state"][0], "code": "4/c"})
    assert back["Location"] == "https://app.example.test/app/calendar?calendar=connected"
    return CalendarAccount.objects.get()


def test_connect_and_list_upcoming_events(client, ws, gcal) -> None:
    account = connect(client, ws)
    assert account.email == "alice@gmail.com"
    assert decrypt(account.refresh_token_encrypted) == "1//cal-refresh"
    body = client.get(f"/api/workspaces/{ws.id}/calendar/").json()
    assert body["configured"] is True and len(body["accounts"]) == 1
    titles = [e["title"] for e in body["events"]]
    assert titles == ["Buyer meeting", "Holiday"]  # soonest first, all-day by its date
    holiday = next(e for e in body["events"] if e["title"] == "Holiday")
    assert holiday["all_day"] is True and holiday["link"] == ""  # unsafe link dropped
    listing = next(r for r in gcal["requests"] if r.url.path.endswith("/events"))
    assert listing.url.params["singleEvents"] == "true"


def test_missing_calendar_permission_is_refused(client, ws, gcal) -> None:
    gcal["granted"] = "openid"
    res = client.post(f"/api/workspaces/{ws.id}/calendar/connect/")
    state = parse_qs(urlparse(res.json()["url"]).query)["state"][0]
    back = client.get("/api/calendar/google/callback/", {"state": state, "code": "4/c"})
    assert "calendar=error" in back["Location"] and not CalendarAccount.objects.exists()


def test_user_adds_event(client, ws, gcal) -> None:
    connect(client, ws)
    res = client.post(
        f"/api/workspaces/{ws.id}/calendar/events/",
        {"title": "Factory visit", "start": iso(24), "end": iso(26), "location": "Gazipur"},
        format="json",
    )
    assert res.status_code == 201, res.content
    assert gcal["created"][0]["summary"] == "Factory visit"
    bad = client.post(
        f"/api/workspaces/{ws.id}/calendar/events/",
        {"title": "x", "start": iso(5), "end": iso(4)},
        format="json",
    )
    assert bad.status_code == 400
    naive = client.post(
        f"/api/workspaces/{ws.id}/calendar/events/",
        {"title": "x", "start": "2026-12-20T10:00", "end": "2026-12-20T11:00"},
        format="json",
    )
    assert naive.status_code == 400 and "timezone" in naive.json()["detail"]


def test_assistant_reads_freely_but_adds_only_after_approval(client, ws, gcal, alice) -> None:
    connect(client, ws)
    ctx = ToolContext(workspace=ws, user=alice)
    listed = TOOLS["list_events"].execute(ctx, TOOLS["list_events"].validate({"days": 3})[0])
    assert "Buyer meeting" in listed
    assert TOOLS["create_event"].risk == "write"
    args, summary = TOOLS["create_event"].validate(
        {"title": "Call Rahim", "start": iso(30), "end": iso(31)}
    )
    assert "Call Rahim" in summary and gcal["created"] == []
    approval = Approval.objects.create(
        workspace=ws, user=alice, tool="create_event", risk="write", summary=summary, arguments=args
    )
    decided = decide(approval_id=approval.pk, workspace=ws, user=alice, approve=True)
    assert decided.status == Approval.Status.EXECUTED
    assert gcal["created"][0]["summary"] == "Call Rahim"
    with pytest.raises(ToolError):
        TOOLS["create_event"].validate({"title": "Past", "start": iso(-5), "end": iso(-4)})


def test_broken_calendar_reports_and_needs_reconnect(client, ws, gcal) -> None:
    account = connect(client, ws)
    gcal["list_status"] = 401
    body = client.get(f"/api/workspaces/{ws.id}/calendar/").json()
    assert body["events"] == [] and body["problems"]
    account.refresh_from_db()
    assert account.status == CalendarAccount.Status.NEEDS_RECONNECT


def test_disconnect_revokes(client, ws, gcal) -> None:
    account = connect(client, ws)
    assert (
        client.delete(f"/api/workspaces/{ws.id}/calendar/accounts/{account.id}/").status_code == 204
    )
    assert not CalendarAccount.objects.exists()
    assert any(r.url.path == "/revoke" for r in gcal["requests"])


def test_calendar_is_private_to_its_owner(client, ws, gcal, make_user) -> None:
    account = connect(client, ws)
    teammate = make_user(email="bob@example.com", name="Bob")
    Membership.objects.create(workspace=ws, user=teammate, role=Role.ADMIN)
    other = APIClient()
    other.force_authenticate(teammate)
    body = other.get(f"/api/workspaces/{ws.id}/calendar/").json()
    assert body["accounts"] == [] and body["events"] == []
    assert (
        other.delete(f"/api/workspaces/{ws.id}/calendar/accounts/{account.id}/").status_code == 404
    )
    res = other.post(
        f"/api/workspaces/{ws.id}/calendar/events/",
        {"account": str(account.id), "title": "x", "start": iso(5), "end": iso(6)},
        format="json",
    )
    assert res.status_code == 404
    stranger = make_user(email="eve@example.com", name="Eve")
    outsider = APIClient()
    outsider.force_authenticate(stranger)
    assert outsider.get(f"/api/workspaces/{ws.id}/calendar/").status_code == 404
    viewer = make_user(email="v@example.com", name="V")
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)
    v = APIClient()
    v.force_authenticate(viewer)
    assert v.post(f"/api/workspaces/{ws.id}/calendar/connect/").status_code == 403


def test_not_configured(client, ws, settings) -> None:
    settings.GOOGLE_OAUTH_CLIENT_ID = None
    assert client.post(f"/api/workspaces/{ws.id}/calendar/connect/").status_code == 409
    assert client.get(f"/api/workspaces/{ws.id}/calendar/").json()["configured"] is False


def test_service_rejects_long_events(gcal, client, ws) -> None:
    account = connect(client, ws)
    start = timezone.now() + timedelta(days=1)
    with pytest.raises(services.CalendarError):
        services.create_event(account, title="x", start=start, end=start + timedelta(days=20))
