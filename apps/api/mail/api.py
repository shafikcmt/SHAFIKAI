from urllib.parse import urlencode

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponseRedirect
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from usage.services import PlanLimitReached
from workspaces.permissions import require_membership, require_writer

from . import google, services, tasks
from .models import Mailbox, MailMessage

PAGE = 50


class MailboxSerializer(serializers.ModelSerializer):
    class Meta:
        model = Mailbox
        fields = ["id", "provider", "email", "status", "last_synced_at", "last_error", "created_at"]


class MessageListSerializer(serializers.ModelSerializer):
    mailbox = serializers.UUIDField(source="mailbox_id")

    class Meta:
        model = MailMessage
        fields = [
            "id",
            "mailbox",
            "from_name",
            "from_email",
            "subject",
            "snippet",
            "received_at",
            "is_unread",
        ]


class MessageDetailSerializer(MessageListSerializer):
    class Meta(MessageListSerializer.Meta):
        fields = [*MessageListSerializer.Meta.fields, "to", "cc", "body_text", "thread_id"]


def _mailbox(request: Request, workspace, mailbox_id) -> Mailbox:
    box = services.mailboxes_for(workspace, request.user).filter(pk=mailbox_id).first()
    if box is None:
        raise NotFound()
    return box


def _my_messages(request: Request, workspace):
    return MailMessage.objects.for_workspace(workspace).filter(mailbox__user=request.user)


@api_view(["GET"])
def mailbox_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    boxes = services.mailboxes_for(membership.workspace, request.user)
    return Response(
        {
            "configured": google.configured(),
            "mailboxes": MailboxSerializer(boxes, many=True).data,
        }
    )


@api_view(["POST"])
def connect(request: Request, workspace_id) -> Response:
    membership = require_writer(request, workspace_id)
    try:
        url = services.start_connect(request, membership.workspace)
    except services.ConnectError as exc:
        return Response({"detail": str(exc), "code": "mail_unavailable"}, status=409)
    except PlanLimitReached as exc:
        return Response({"detail": str(exc), "code": "plan_limit"}, status=403)
    return Response({"url": url})


@api_view(["GET"])
def google_callback(request: Request):
    """Google sends the browser back here. Always ends on the Mail page with a short result."""
    params = request.query_params
    outcome: dict[str, str] = {}
    if params.get("error"):
        request.session.pop(services.SESSION_KEY, None)
        outcome["mail"] = "denied"
    else:
        try:
            mailbox = services.finish_connect(
                request, state=str(params.get("state", "")), code=str(params.get("code", ""))
            )
            tasks.sync_one_mailbox.delay(str(mailbox.pk))
            outcome["mail"] = "connected"
        except (services.ConnectError, google.GoogleError, PlanLimitReached) as exc:
            outcome = {"mail": "error", "reason": str(exc)[:200]}
    return HttpResponseRedirect(f"{settings.WEB_ORIGIN.rstrip('/')}/app/mail?{urlencode(outcome)}")


@api_view(["DELETE"])
def mailbox_detail(request: Request, workspace_id, mailbox_id) -> Response:
    membership = require_membership(request, workspace_id)
    services.disconnect(_mailbox(request, membership.workspace, mailbox_id), request=request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
def mailbox_sync(request: Request, workspace_id, mailbox_id) -> Response:
    membership = require_membership(request, workspace_id)
    box = _mailbox(request, membership.workspace, mailbox_id)
    tasks.sync_one_mailbox.delay(str(box.pk))
    return Response({"status": "queued"}, status=status.HTTP_202_ACCEPTED)


@api_view(["GET"])
def message_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    messages = _my_messages(request, membership.workspace)
    if box := request.query_params.get("mailbox"):
        messages = messages.filter(mailbox_id=_mailbox(request, membership.workspace, box).pk)
    if q := str(request.query_params.get("q", "")).strip()[:100]:
        messages = messages.filter(
            Q(subject__icontains=q) | Q(from_email__icontains=q) | Q(from_name__icontains=q)
        )
    if request.query_params.get("unread") == "1":
        messages = messages.filter(is_unread=True)
    return Response(MessageListSerializer(messages[:PAGE], many=True).data)


@api_view(["GET"])
def message_detail(request: Request, workspace_id, message_id) -> Response:
    membership = require_membership(request, workspace_id)
    msg = _my_messages(request, membership.workspace).filter(pk=message_id).first()
    if msg is None:
        raise NotFound()
    return Response(MessageDetailSerializer(msg).data)
