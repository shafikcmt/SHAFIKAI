import json

from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from audit.services import record
from workspaces.permissions import require_membership, require_writer

from . import services
from .models import MemoryItem, Note


class MemorySerializer(serializers.ModelSerializer):
    content = serializers.CharField(max_length=500, trim_whitespace=True)

    class Meta:
        model = MemoryItem
        fields = ["id", "content", "created_at", "updated_at"]


class NoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Note
        fields = ["id", "title", "body", "created_at", "updated_at"]


def _guard(request: Request, workspace_id):
    if request.method in ("GET", "HEAD"):
        return require_membership(request, workspace_id)
    return require_writer(request, workspace_id)


@api_view(["GET", "POST"])
def memory_list(request: Request, workspace_id) -> Response:
    membership = _guard(request, workspace_id)
    if request.method == "POST":
        data = MemorySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        item = services.save_memory(
            workspace=membership.workspace,
            user=request.user,
            content=data.validated_data["content"],
        )
        return Response(MemorySerializer(item).data, status=status.HTTP_201_CREATED)
    items = services.mine(membership.workspace, request.user)
    return Response(MemorySerializer(items, many=True).data)


@api_view(["PATCH", "DELETE"])
def memory_detail(request: Request, workspace_id, item_id) -> Response:
    membership = _guard(request, workspace_id)
    item = services.mine(membership.workspace, request.user).filter(pk=item_id).first()
    if item is None:
        raise NotFound()
    if request.method == "DELETE":
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    data = MemorySerializer(item, data=request.data, partial=True)
    data.is_valid(raise_exception=True)
    services.update_memory(item, data.validated_data.get("content", item.content))
    return Response(MemorySerializer(item).data)


@api_view(["GET"])
def memory_export(request: Request, workspace_id) -> HttpResponse:
    membership = require_membership(request, workspace_id)
    items = MemorySerializer(services.mine(membership.workspace, request.user), many=True).data
    record("memory.exported", request=request, workspace=membership.workspace, count=len(items))
    body = json.dumps(
        {"exported_at": timezone.now().isoformat(), "memories": items}, default=str, indent=2
    )
    response = HttpResponse(body, content_type="application/json")
    response["Content-Disposition"] = 'attachment; filename="memory-export.json"'
    return response


def _notes(membership, user):
    return Note.objects.for_workspace(membership.workspace).filter(user=user)


@api_view(["GET", "POST"])
def note_list(request: Request, workspace_id) -> Response:
    membership = _guard(request, workspace_id)
    if request.method == "POST":
        data = NoteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        note = data.save(workspace=membership.workspace, user=request.user)
        return Response(NoteSerializer(note).data, status=status.HTTP_201_CREATED)
    return Response(NoteSerializer(_notes(membership, request.user)[:200], many=True).data)


@api_view(["PATCH", "DELETE"])
def note_detail(request: Request, workspace_id, note_id) -> Response:
    membership = _guard(request, workspace_id)
    note = _notes(membership, request.user).filter(pk=note_id).first()
    if note is None:
        raise NotFound()
    if request.method == "DELETE":
        note.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    data = NoteSerializer(note, data=request.data, partial=True)
    data.is_valid(raise_exception=True)
    data.save()
    return Response(data.data)
