from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_gateway.router import RoutingError, resolve
from audit.services import record
from conversations.models import Conversation
from memory import services as memory
from memory.models import MemoryItem, MemoryStatus
from tasks.digest import build_digest
from tasks.models import Digest, Note, Reminder
from usage.services import LimitExceeded
from workspaces.access import get_workspace

from .models import AgentRun, Approval, Language
from .services import DeviceApprovalRequired, decide, get_persona, run_agent


class PersonaSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=60)
    personality = serializers.CharField(max_length=1000, allow_blank=True, required=False)
    language = serializers.ChoiceField(choices=Language.choices)
    digest_enabled = serializers.BooleanField(required=False)


def _persona_data(p) -> dict:
    return {
        "name": p.name,
        "personality": p.personality,
        "language": p.language,
        "digest_enabled": p.digest_enabled,
    }


class PersonaView(APIView):
    def get(self, request, ws):
        return Response(_persona_data(get_persona(get_workspace(request, ws))))

    def put(self, request, ws):
        workspace = get_workspace(request, ws, write=True)
        s = PersonaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        persona = get_persona(workspace)
        for field, value in s.validated_data.items():
            setattr(persona, field, value)
        persona.save()
        record("persona.updated", request=request, actor=request.user, workspace=workspace)
        return Response(_persona_data(persona))


class MemorySerializer(serializers.ModelSerializer):
    class Meta:
        model = MemoryItem
        fields = ["id", "content", "status", "source", "created_at"]
        read_only_fields = ["id", "status", "source", "created_at"]


def _memory(request, ws, mid, write=False) -> MemoryItem:
    workspace = get_workspace(request, ws, write=write)
    return get_object_or_404(MemoryItem.objects.for_workspace(workspace), pk=mid)


class MemoryListView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        qs = MemoryItem.objects.for_workspace(workspace)
        if status := request.query_params.get("status"):
            qs = qs.filter(status=status)
        return Response(MemorySerializer(qs, many=True).data)

    def post(self, request, ws):
        workspace = get_workspace(request, ws, write=True)
        s = MemorySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        item = memory.add_memory(workspace, s.validated_data["content"])
        return Response(MemorySerializer(item).data, status=201)


class MemoryDetailView(APIView):
    def patch(self, request, ws, mid):
        item = _memory(request, ws, mid, write=True)
        s = MemorySerializer(item, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        if "content" in s.validated_data:
            memory.update_content(item, s.validated_data["content"])
        return Response(MemorySerializer(item).data)

    def delete(self, request, ws, mid):
        _memory(request, ws, mid, write=True).delete()
        return Response(status=204)


class MemoryAcceptView(APIView):
    def post(self, request, ws, mid):
        item = _memory(request, ws, mid, write=True)
        item.status = MemoryStatus.SAVED
        item.save(update_fields=["status", "updated_at"])
        return Response(MemorySerializer(item).data)


class MemoryExportView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        items = MemoryItem.objects.for_workspace(workspace).filter(status=MemoryStatus.SAVED)
        record("memory.exported", request=request, actor=request.user, workspace=workspace)
        return Response(
            {"memories": [{"content": m.content, "created_at": m.created_at} for m in items]}
        )


class NoteListView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        return Response(
            [
                {"id": n.id, "title": n.title, "body": n.body}
                for n in Note.objects.filter(workspace=workspace)
            ]
        )


class ReminderListView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        qs = Reminder.objects.filter(workspace=workspace)
        return Response(
            [{"id": r.id, "text": r.text, "due_at": r.due_at, "done": r.done} for r in qs]
        )


class RunIn(serializers.Serializer):
    content = serializers.CharField(max_length=8000)
    conversation_id = serializers.UUIDField(required=False)
    model = serializers.CharField(required=False, allow_blank=True)


def _run_data(run: AgentRun) -> dict:
    return {
        "id": run.id,
        "conversation_id": run.conversation_id,
        "status": run.status,
        "steps": run.steps,
        "tokens": run.tokens,
        "reply": run.conversation.messages.filter(role="assistant").last().content,
        "approvals": [_approval_data(a) for a in run.approvals.all()],
    }


class RunCreateView(APIView):
    def post(self, request, ws):
        workspace = get_workspace(request, ws, write=True)
        s = RunIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if cid := d.get("conversation_id"):
            conv = get_object_or_404(Conversation.objects.for_workspace(workspace), pk=cid)
        else:
            conv = Conversation.objects.create(workspace=workspace, created_by=request.user)
        try:
            route = resolve(workspace, d.get("model") or None)
            run = run_agent(
                workspace=workspace,
                user=request.user,
                conversation=conv,
                content=d["content"],
                route=route,
            )
        except RoutingError as exc:
            return Response({"detail": str(exc)}, status=403)
        except LimitExceeded as exc:
            return Response({"detail": str(exc), "code": "limit_exceeded"}, status=429)
        return Response(_run_data(run), status=201)


class RunDetailView(APIView):
    def get(self, request, ws, rid):
        workspace = get_workspace(request, ws)
        run = get_object_or_404(AgentRun.objects.filter(workspace=workspace), pk=rid)
        return Response(_run_data(run))


def _approval_data(a: Approval) -> dict:
    return {
        "id": a.id,
        "tool": a.tool,
        "risk": a.risk,
        "args": a.args,
        "status": a.status,
        "result": a.result,
        "created_at": a.created_at,
    }


class ApprovalListView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        qs = Approval.objects.filter(workspace=workspace)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response([_approval_data(a) for a in qs])


class ApprovalDecisionView(APIView):
    approve = True

    def post(self, request, ws, aid):
        workspace = get_workspace(request, ws, write=True)
        approval = get_object_or_404(Approval.objects.filter(workspace=workspace), pk=aid)
        try:
            with transaction.atomic():
                approval = decide(
                    approval, approve=self.approve, user=request.user, request=request
                )
        except DeviceApprovalRequired:
            return Response(
                {
                    "detail": "Device actions are approved on your PC (desktop app).",
                    "code": "device_approval_required",
                },
                status=409,
            )
        return Response(_approval_data(approval))


class RejectView(ApprovalDecisionView):
    approve = False


class DigestListView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        return Response(
            [
                {"id": d.id, "content": d.content, "created_at": d.created_at}
                for d in Digest.objects.filter(workspace=workspace)[:20]
            ]
        )

    def post(self, request, ws):
        """Generate a digest now (the scheduled job does this daily for opted-in workspaces)."""
        workspace = get_workspace(request, ws, write=True)
        d = Digest.objects.create(workspace=workspace, content=build_digest(get_persona(workspace)))
        return Response({"id": d.id, "content": d.content, "created_at": d.created_at}, status=201)
