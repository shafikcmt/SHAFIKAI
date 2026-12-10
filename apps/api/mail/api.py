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

from . import assistant, imap, importance, services, tasks
from .errors import MailProviderError
from .models import Mailbox, MailDraft, MailMessage

PAGE = 50


class MailboxSerializer(serializers.ModelSerializer):
    class Meta:
        model = Mailbox
        fields = ["id", "provider", "email", "status", "last_synced_at", "last_error", "created_at"]


class MessageListSerializer(serializers.ModelSerializer):
    mailbox = serializers.UUIDField(source="mailbox_id")
    important_reason = serializers.SerializerMethodField()

    def get_important_reason(self, obj: MailMessage) -> str:
        return importance.reason(obj.labels or [], obj.subject)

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
            "important_reason",
        ]


class DraftSerializer(serializers.ModelSerializer):
    mailbox_email = serializers.EmailField(source="mailbox.email", read_only=True)

    class Meta:
        model = MailDraft
        fields = [
            "id",
            "mailbox",
            "mailbox_email",
            "reply_to",
            "to",
            "cc",
            "subject",
            "body",
            "status",
            "ai_written",
            "sent_at",
            "last_error",
            "created_at",
        ]


class MessageDetailSerializer(MessageListSerializer):
    draft = serializers.SerializerMethodField()

    class Meta(MessageListSerializer.Meta):
        fields = [*MessageListSerializer.Meta.fields, "to", "cc", "body_text", "thread_id", "draft"]

    def get_draft(self, obj: MailMessage):
        draft = (
            obj.drafts.filter(user_id=obj.mailbox.user_id)
            .exclude(status=MailDraft.Status.SENT)
            .select_related("mailbox")
            .first()
        )
        return DraftSerializer(draft).data if draft else None


class SummaryInput(serializers.Serializer):
    mailbox = serializers.UUIDField(required=False)
    language = serializers.ChoiceField(choices=["en", "bn"], default="en")


class DraftInput(serializers.Serializer):
    instructions = serializers.CharField(max_length=500, required=False, allow_blank=True)
    language = serializers.ChoiceField(choices=["", "en", "bn"], default="")


class SendInput(serializers.Serializer):
    to = serializers.CharField(max_length=2000)
    cc = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    subject = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    body = serializers.CharField(max_length=50_000)


def _ai_error(exc: Exception) -> Response:
    if isinstance(exc, assistant.MailAIError):
        return Response({"detail": str(exc), "code": exc.code}, status=exc.status)
    return Response({"detail": str(exc), "code": "plan_limit"}, status=403)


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
            # Kept for older clients: true when Gmail can be connected.
            "configured": services.client_for(Mailbox.Provider.GMAIL).configured(),
            "providers": {
                provider: services.client_for(provider).configured()
                for provider in services.ALL_CLIENTS
            },
            "mailboxes": MailboxSerializer(boxes, many=True).data,
            "ai": assistant.ai_status(membership.workspace),
        }
    )


@api_view(["POST"])
def connect(request: Request, workspace_id) -> Response:
    membership = require_writer(request, workspace_id)
    provider = str(request.data.get("provider") or Mailbox.Provider.GMAIL)
    try:
        url = services.start_connect(request, membership.workspace, provider)
    except services.ConnectError as exc:
        return Response({"detail": str(exc), "code": "mail_unavailable"}, status=409)
    except PlanLimitReached as exc:
        return Response({"detail": str(exc), "code": "plan_limit"}, status=403)
    return Response({"url": url})


def _callback(request: Request, provider: str):
    """The provider sends the browser back here. Always ends on the Mail page with a result."""
    params = request.query_params
    outcome: dict[str, str] = {}
    if params.get("error"):
        request.session.pop(services.SESSION_KEY, None)
        outcome["mail"] = "denied"
    else:
        try:
            mailbox = services.finish_connect(
                request,
                provider=provider,
                state=str(params.get("state", "")),
                code=str(params.get("code", "")),
            )
            tasks.sync_one_mailbox.delay(str(mailbox.pk))
            outcome["mail"] = "connected"
        except (services.ConnectError, MailProviderError, PlanLimitReached) as exc:
            outcome = {"mail": "error", "reason": str(exc)[:200]}
    return HttpResponseRedirect(f"{settings.WEB_ORIGIN.rstrip('/')}/app/mail?{urlencode(outcome)}")


@api_view(["GET"])
def google_callback(request: Request):
    return _callback(request, Mailbox.Provider.GMAIL)


@api_view(["GET"])
def microsoft_callback(request: Request):
    return _callback(request, Mailbox.Provider.OUTLOOK)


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
    if request.query_params.get("important") == "1":
        messages = messages.filter(importance.important_q())
    return Response(MessageListSerializer(messages[:PAGE], many=True).data)


@api_view(["GET"])
def message_detail(request: Request, workspace_id, message_id) -> Response:
    membership = require_membership(request, workspace_id)
    msg = _my_messages(request, membership.workspace).filter(pk=message_id).first()
    if msg is None:
        raise NotFound()
    return Response(MessageDetailSerializer(msg).data)


@api_view(["POST"])
def summary(request: Request, workspace_id) -> Response:
    membership = require_writer(request, workspace_id)
    data = SummaryInput(data=request.data)
    data.is_valid(raise_exception=True)
    box = None
    if box_id := data.validated_data.get("mailbox"):
        box = _mailbox(request, membership.workspace, box_id)
    try:
        result = assistant.summarize(
            workspace=membership.workspace,
            user=request.user,
            mailbox=box,
            language=data.validated_data["language"],
        )
    except (assistant.MailAIError, PlanLimitReached) as exc:
        return _ai_error(exc)
    return Response(result)


@api_view(["POST"])
def draft_reply(request: Request, workspace_id, message_id) -> Response:
    membership = require_writer(request, workspace_id)
    msg = (
        _my_messages(request, membership.workspace)
        .select_related("mailbox")
        .filter(pk=message_id)
        .first()
    )
    if msg is None:
        raise NotFound()
    data = DraftInput(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        draft = assistant.draft_reply(
            workspace=membership.workspace,
            user=request.user,
            message=msg,
            instructions=data.validated_data.get("instructions", "").strip(),
            language=data.validated_data["language"],
        )
    except (assistant.MailAIError, PlanLimitReached) as exc:
        return _ai_error(exc)
    return Response(DraftSerializer(draft).data, status=status.HTTP_201_CREATED)


def _my_draft(request: Request, workspace, draft_id) -> MailDraft:
    draft = (
        MailDraft.objects.for_workspace(workspace)
        .select_related("mailbox")
        .filter(pk=draft_id, user=request.user)
        .first()
    )
    if draft is None:
        raise NotFound()
    return draft


@api_view(["DELETE"])
def draft_detail(request: Request, workspace_id, draft_id) -> Response:
    membership = require_writer(request, workspace_id)
    draft = _my_draft(request, membership.workspace, draft_id)
    if draft.status == MailDraft.Status.DRAFT:
        draft.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
def draft_send(request: Request, workspace_id, draft_id) -> Response:
    membership = require_writer(request, workspace_id)
    _my_draft(request, membership.workspace, draft_id)  # 404 before reading the input
    data = SendInput(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        draft = assistant.send(
            draft_id=draft_id,
            workspace=membership.workspace,
            user=request.user,
            request=request,
            **data.validated_data,
        )
    except assistant.MailAIError as exc:
        return _ai_error(exc)
    return Response(DraftSerializer(draft).data)


class ImapInput(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(max_length=200, trim_whitespace=False)
    username = serializers.CharField(max_length=320, required=False, allow_blank=True)
    imap_host = serializers.CharField(max_length=253, required=False, allow_blank=True)
    imap_port = serializers.ChoiceField(choices=sorted(imap.IMAP_PORTS), required=False)
    smtp_host = serializers.CharField(max_length=253, required=False, allow_blank=True)
    smtp_port = serializers.ChoiceField(choices=sorted(imap.SMTP_PORTS), required=False)


@api_view(["GET"])
def imap_guess(request: Request, workspace_id) -> Response:
    """Known server settings for an address, so most people only type their app password."""
    require_membership(request, workspace_id)
    address = str(request.query_params.get("email", ""))[:320]
    return Response({"settings": imap.guess_settings(address) if "@" in address else None})


@api_view(["POST"])
def imap_connect(request: Request, workspace_id) -> Response:
    membership = require_writer(request, workspace_id)
    data = ImapInput(data=request.data)
    data.is_valid(raise_exception=True)
    values = dict(data.validated_data)
    email, password = values.pop("email"), values.pop("password")
    try:
        mailbox = services.connect_imap(
            request, membership.workspace, email=email, password=password, server=values
        )
    except PlanLimitReached as exc:
        return Response({"detail": str(exc), "code": "plan_limit"}, status=403)
    except (services.ConnectError, MailProviderError) as exc:
        return Response({"detail": str(exc), "code": "imap_failed"}, status=400)
    tasks.sync_one_mailbox.delay(str(mailbox.pk))
    return Response(MailboxSerializer(mailbox).data, status=status.HTTP_201_CREATED)
