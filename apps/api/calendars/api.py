from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponseRedirect
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from mail import google
from mail.errors import MailProviderError
from workspaces.permissions import require_membership, require_writer

from . import services
from .models import CalendarAccount


class AccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = CalendarAccount
        fields = ["id", "provider", "email", "status", "last_error", "created_at"]


class EventInput(serializers.Serializer):
    account = serializers.UUIDField(required=False)
    title = serializers.CharField(max_length=300)
    start = serializers.CharField(max_length=40)
    end = serializers.CharField(max_length=40)
    description = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    location = serializers.CharField(max_length=300, required=False, allow_blank=True)


def _account(request: Request, workspace, account_id) -> CalendarAccount:
    account = services.accounts_for(workspace, request.user).filter(pk=account_id).first()
    if account is None:
        raise NotFound()
    return account


@api_view(["GET"])
def overview(request: Request, workspace_id) -> Response:
    """Connected calendars and the events of the next days."""
    membership = require_membership(request, workspace_id)
    accounts = services.accounts_for(membership.workspace, request.user)
    events, problems = services.upcoming(membership.workspace, request.user)
    return Response(
        {
            "configured": google.configured(),
            "accounts": AccountSerializer(accounts, many=True).data,
            "events": [services.as_dict(e) for e in events],
            "problems": problems,
        }
    )


@api_view(["POST"])
def connect(request: Request, workspace_id) -> Response:
    membership = require_writer(request, workspace_id)
    try:
        url = services.start_connect(request, membership.workspace)
    except services.CalendarError as exc:
        return Response({"detail": str(exc), "code": "calendar_unavailable"}, status=409)
    return Response({"url": url})


@api_view(["GET"])
def google_callback(request: Request):
    params = request.query_params
    if params.get("error"):
        request.session.pop(services.SESSION_KEY, None)
        outcome = {"calendar": "denied"}
    else:
        try:
            services.finish_connect(
                request, state=str(params.get("state", "")), code=str(params.get("code", ""))
            )
            outcome = {"calendar": "connected"}
        except (services.CalendarError, MailProviderError) as exc:
            outcome = {"calendar": "error", "reason": str(exc)[:200]}
    web = settings.WEB_ORIGIN.rstrip("/")
    return HttpResponseRedirect(f"{web}/app/calendar?{urlencode(outcome)}")


@api_view(["DELETE"])
def account_detail(request: Request, workspace_id, account_id) -> Response:
    membership = require_membership(request, workspace_id)
    services.disconnect(_account(request, membership.workspace, account_id), request=request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
def create_event(request: Request, workspace_id) -> Response:
    """The user adds an event themselves (the assistant's own requests go through Approvals)."""
    membership = require_writer(request, workspace_id)
    data = EventInput(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    try:
        account = (
            _account(request, membership.workspace, v["account"])
            if v.get("account")
            else services.first_account(membership.workspace, request.user)
        )
        event = services.create_event(
            account,
            title=v["title"],
            start=services.parse_when(v["start"], "start"),
            end=services.parse_when(v["end"], "end"),
            description=v.get("description", ""),
            location=v.get("location", ""),
        )
    except services.CalendarError as exc:
        return Response({"detail": str(exc), "code": "calendar_error"}, status=400)
    return Response(services.as_dict(event), status=status.HTTP_201_CREATED)
