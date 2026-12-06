from django.conf import settings
from django.db import transaction
from django.http import StreamingHttpResponse
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_gateway.router import RoutingError, resolve
from usage.services import LimitExceeded, reserve
from workspaces.access import get_workspace

from .models import Conversation, Message
from .serializers import (
    ConversationDetailSerializer,
    ConversationSerializer,
    SendMessageSerializer,
)
from .streaming import estimate_tokens, run_turn


def _conversation(request, ws, cid, *, write=False) -> Conversation:
    workspace = get_workspace(request, ws, write=write)
    return get_object_or_404(Conversation.objects.for_workspace(workspace), pk=cid)


class ConversationListView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        qs = Conversation.objects.for_workspace(workspace)
        return Response(ConversationSerializer(qs, many=True).data)

    def post(self, request, ws):
        workspace = get_workspace(request, ws, write=True)
        title = str(request.data.get("title") or "New chat")[:200]
        conv = Conversation.objects.create(
            workspace=workspace, created_by=request.user, title=title
        )
        return Response(ConversationSerializer(conv).data, status=201)


class ConversationDetailView(APIView):
    def get(self, request, ws, cid):
        return Response(ConversationDetailSerializer(_conversation(request, ws, cid)).data)

    def delete(self, request, ws, cid):
        _conversation(request, ws, cid, write=True).delete()
        return Response(status=204)


class SendMessageView(APIView):
    def post(self, request, ws, cid):
        conv = _conversation(request, ws, cid, write=True)
        workspace = conv.workspace
        s = SendMessageSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        content = s.validated_data["content"]

        try:
            route = resolve(workspace, s.validated_data.get("model") or None)
        except RoutingError as exc:
            return Response({"detail": str(exc)}, status=403)  # never silently fall back
        try:
            reservation = reserve(
                workspace,
                estimate_tokens(content) + settings.AI_MAX_OUTPUT_TOKENS,
                route.key_source,
            )
        except LimitExceeded as exc:
            return Response({"detail": str(exc), "code": "limit_exceeded"}, status=429)

        with transaction.atomic():
            Message.objects.create(conversation=conv, role="user", content=content)
            if conv.title == "New chat":
                conv.title = content[:60]
                conv.save(update_fields=["title"])

        response = StreamingHttpResponse(
            run_turn(
                conversation=conv,
                user=request.user,
                route=route,
                prompt=content,
                reservation=reservation,
            ),
            content_type="text/event-stream",
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response
