"""Conversations and streaming messages (Server-Sent Events)."""

import json
from collections.abc import Iterator

from django.core.cache import cache
from django.db.models import QuerySet
from django.http import StreamingHttpResponse
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from ai_gateway import services as gateway
from ai_gateway.models import AIModel
from ai_gateway.providers import Message as PromptMessage
from usage.models import UsageEvent
from usage.services import LimitExceeded
from workspaces.models import Role
from workspaces.permissions import require_membership

from .models import Conversation, Message

HISTORY_LIMIT = 20
CANCEL_TTL = 600


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ["id", "role", "content", "status", "error", "model_key", "created_at"]


class ConversationSerializer(serializers.ModelSerializer):
    model = serializers.SlugRelatedField(
        slug_field="key",
        queryset=AIModel.objects.filter(enabled=True),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Conversation
        fields = ["id", "title", "model", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class SendSerializer(serializers.Serializer):
    content = serializers.CharField(max_length=8000, trim_whitespace=True)


def _mine(request: Request, membership) -> QuerySet[Conversation]:
    return Conversation.objects.for_workspace(membership.workspace).filter(user=request.user)


def _conversation(request: Request, membership, conversation_id) -> Conversation:
    conversation = _mine(request, membership).filter(pk=conversation_id).first()
    if conversation is None:
        raise NotFound()
    return conversation


def _can_write(membership) -> bool:
    return membership.role != Role.VIEWER


@api_view(["GET", "POST"])
def conversation_list(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    if request.method == "GET":
        return Response(ConversationSerializer(_mine(request, membership)[:100], many=True).data)
    if not _can_write(membership):
        return Response({"detail": "Viewers cannot start chats."}, status=403)
    serializer = ConversationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    conversation = serializer.save(workspace=membership.workspace, user=request.user)
    return Response(ConversationSerializer(conversation).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH", "DELETE"])
def conversation_detail(request: Request, workspace_id, conversation_id) -> Response:
    membership = require_membership(request, workspace_id)
    conversation = _conversation(request, membership, conversation_id)
    if request.method == "DELETE":
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    if request.method == "PATCH":
        serializer = ConversationSerializer(conversation, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
    data = ConversationSerializer(conversation).data
    data["messages"] = MessageSerializer(conversation.messages.all(), many=True).data
    return Response(data)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _cancel_key(message_id) -> str:
    return f"chat-cancel:{message_id}"


def _history(conversation: Conversation) -> tuple[PromptMessage, ...]:
    recent = list(
        conversation.messages.filter(status=Message.Status.COMPLETE).order_by("-created_at")[
            :HISTORY_LIMIT
        ]
    )
    return tuple(PromptMessage(role=m.role, content=m.content) for m in reversed(recent))


@api_view(["POST"])
def send_message(request: Request, workspace_id, conversation_id):
    membership = require_membership(request, workspace_id)
    conversation = _conversation(request, membership, conversation_id)
    if not _can_write(membership):
        return Response({"detail": "Viewers cannot send messages."}, status=403)
    body = SendSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    content = body.validated_data["content"]

    model = conversation.model or gateway.default_model(membership.workspace)
    if model is None:
        return Response(
            {"detail": "No AI model is set up yet.", "code": "model_unavailable"}, status=409
        )
    prompt = (*_history(conversation), PromptMessage(role="user", content=content))
    try:
        call = gateway.prepare(
            workspace=membership.workspace, user=request.user, model=model, messages=prompt
        )
    except LimitExceeded as exc:
        return Response(
            {"detail": str(exc), "code": "limit_exceeded", "period": exc.period}, status=429
        )
    except gateway.RouteError as exc:
        return Response({"detail": str(exc), "code": "model_unavailable"}, status=409)

    user_msg = Message.objects.create(
        workspace=membership.workspace,
        conversation=conversation,
        role=Message.Role.USER,
        content=content,
    )
    reply = Message.objects.create(
        workspace=membership.workspace,
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        status=Message.Status.STREAMING,
        model_key=model.key,
    )
    if not conversation.title:
        conversation.title = content[:60]
    conversation.save(update_fields=["title", "updated_at"])

    def events() -> Iterator[str]:
        outcome = gateway.StreamOutcome()
        yield _sse(
            "start",
            {
                "user_message": MessageSerializer(user_msg).data,
                "assistant_message_id": str(reply.pk),
                "model": model.key,
            },
        )
        try:
            for delta in gateway.run(call, outcome, lambda: bool(cache.get(_cancel_key(reply.pk)))):
                yield _sse("delta", {"text": delta})
        finally:
            reply.content = outcome.content
            reply.usage_event = outcome.event
            if outcome.outcome == UsageEvent.Outcome.ERROR:
                reply.status, reply.error = Message.Status.ERROR, outcome.error or ""
            elif outcome.outcome == UsageEvent.Outcome.CANCELLED:
                reply.status = Message.Status.CANCELLED
            else:
                reply.status = Message.Status.COMPLETE
            reply.save(update_fields=["content", "usage_event", "status", "error", "updated_at"])
            cache.delete(_cancel_key(reply.pk))
        if reply.status == Message.Status.ERROR:
            yield _sse("error", {"detail": reply.error, "message": MessageSerializer(reply).data})
        else:
            yield _sse("done", {"message": MessageSerializer(reply).data})

    response = StreamingHttpResponse(events(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


@api_view(["POST"])
def cancel_message(request: Request, workspace_id, conversation_id, message_id) -> Response:
    membership = require_membership(request, workspace_id)
    conversation = _conversation(request, membership, conversation_id)
    message = conversation.messages.filter(pk=message_id, role=Message.Role.ASSISTANT).first()
    if message is None:
        raise NotFound()
    if message.status == Message.Status.STREAMING:
        cache.set(_cancel_key(message.pk), 1, CANCEL_TTL)
    return Response({"status": message.status}, status=status.HTTP_202_ACCEPTED)
