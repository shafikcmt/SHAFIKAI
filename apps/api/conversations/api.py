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

from agents import services as agent_services
from agents import tools as agent_tools
from agents.models import AgentRun
from agents.runtime import build_graph, stream_run
from ai_gateway import services as gateway
from ai_gateway.models import AIModel
from ai_gateway.providers import Message as PromptMessage
from usage.services import LimitExceeded
from workspaces.models import Role
from workspaces.permissions import require_membership

from .models import Conversation, Message

HISTORY_LIMIT = 20
CANCEL_TTL = 600


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = [
            "id",
            "role",
            "content",
            "status",
            "error",
            "model_key",
            "created_at",
            "tool_log",
        ]

    tool_log = serializers.SerializerMethodField()

    def get_tool_log(self, obj: Message) -> list:
        return obj.agent_run.log if obj.agent_run_id else []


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
    data["messages"] = MessageSerializer(
        conversation.messages.select_related("agent_run"), many=True
    ).data
    return Response(data)


def _finish(run: AgentRun, reply: Message, state: dict, streamed: str) -> None:
    status = state.get("status") or AgentRun.Status.ERROR
    if status == AgentRun.Status.RUNNING:  # the client went away mid-run
        status = AgentRun.Status.CANCELLED
    if state.get("waiting") and status == AgentRun.Status.COMPLETE:
        status = AgentRun.Status.WAITING
    run.status = status
    run.steps = state.get("steps", 0)
    run.cost_micros = state.get("cost", 0)
    run.tokens = state.get("tokens", 0)
    run.stop_reason = (state.get("stop_reason") or "")[:200]
    run.save()
    reply.content = state.get("final") or streamed
    if status == AgentRun.Status.ERROR:
        reply.status, reply.error = Message.Status.ERROR, run.stop_reason or "The run failed."
    elif status == AgentRun.Status.CANCELLED:
        reply.status = Message.Status.CANCELLED
    else:
        reply.status = Message.Status.COMPLETE
        if status == AgentRun.Status.STOPPED and not reply.content:
            reply.content = run.stop_reason
    reply.save(update_fields=["content", "status", "error", "updated_at"])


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

    workspace = membership.workspace
    model = conversation.model or gateway.default_model(workspace)
    if model is None:
        return Response(
            {"detail": "No AI model is set up yet.", "code": "model_unavailable"}, status=409
        )
    persona = agent_services.persona_for(workspace, request.user)
    prompt = [
        agent_services.system_prompt(persona=persona, user=request.user, query=content),
        *_history(conversation),
        PromptMessage(role="user", content=content),
    ]
    try:
        first_call = gateway.prepare(
            workspace=workspace,
            user=request.user,
            model=model,
            messages=tuple(prompt),
            purpose="agent",
            tools=agent_tools.specs(),
        )
    except LimitExceeded as exc:
        return Response(
            {"detail": str(exc), "code": "limit_exceeded", "period": exc.period}, status=429
        )
    except gateway.RouteError as exc:
        return Response({"detail": str(exc), "code": "model_unavailable"}, status=409)

    user_msg = Message.objects.create(
        workspace=workspace, conversation=conversation, role=Message.Role.USER, content=content
    )
    run = AgentRun.objects.create(workspace=workspace, user=request.user, conversation=conversation)
    reply = Message.objects.create(
        workspace=workspace,
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        status=Message.Status.STREAMING,
        model_key=model.key,
        agent_run=run,
    )
    if not conversation.title:
        conversation.title = content[:60]
    conversation.save(update_fields=["title", "updated_at"])

    def is_cancelled() -> bool:
        return bool(cache.get(_cancel_key(reply.pk)))

    graph = build_graph(
        workspace=workspace,
        user=request.user,
        model=model,
        run=run,
        first_call=first_call,
        is_cancelled=is_cancelled,
    )

    def events() -> Iterator[str]:
        yield _sse(
            "start",
            {
                "user_message": MessageSerializer(user_msg).data,
                "assistant_message_id": str(reply.pk),
                "model": model.key,
                "persona": persona.name,
            },
        )
        state: dict = {"status": AgentRun.Status.ERROR, "final": "", "stop_reason": ""}
        streamed: list[str] = []
        try:
            for kind, item in stream_run(graph, prompt):
                if kind == "state":
                    state = item
                elif item["type"] == "delta":
                    streamed.append(item["text"])
                    yield _sse("delta", {"text": item["text"]})
                else:
                    yield _sse("tool", {k: v for k, v in item.items() if k != "type"})
        finally:
            _finish(run, reply, state, "".join(streamed))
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
