from django.conf import settings
from rest_framework import serializers, status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.exceptions import NotFound
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from audit.services import record
from usage.services import PlanLimitReached
from workspaces.permissions import require_membership, require_writer

from . import services
from .extract import ExtractError
from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "title", "kind", "size_bytes", "chunk_count", "created_at"]


@api_view(["GET", "POST"])
@parser_classes([MultiPartParser])
def document_list(request: Request, workspace_id) -> Response:
    if request.method == "GET":
        membership = require_membership(request, workspace_id)
        docs = Document.objects.for_workspace(membership.workspace)
        return Response(DocumentSerializer(docs, many=True).data)

    membership = require_writer(request, workspace_id)
    upload = request.FILES.get("file")
    if upload is None:
        return Response({"detail": "Choose a file to add."}, status=400)
    max_bytes = settings.KNOWLEDGE_MAX_UPLOAD_MB * 1024 * 1024
    if upload.size > max_bytes:
        return Response(
            {"detail": f"Files can be at most {settings.KNOWLEDGE_MAX_UPLOAD_MB} MB."}, status=400
        )
    try:
        doc = services.add_document(
            workspace=membership.workspace,
            user=request.user,
            filename=upload.name or "document",
            data=upload.read(),
        )
    except ExtractError as exc:
        return Response({"detail": str(exc), "code": "unreadable"}, status=400)
    except PlanLimitReached as exc:
        return Response({"detail": str(exc), "code": "plan_limit"}, status=403)
    record(
        "knowledge.document.added",
        request=request,
        workspace=membership.workspace,
        document=str(doc.pk),
    )
    return Response(DocumentSerializer(doc).data, status=status.HTTP_201_CREATED)


@api_view(["DELETE"])
def document_detail(request: Request, workspace_id, document_id) -> Response:
    membership = require_writer(request, workspace_id)
    doc = Document.objects.for_workspace(membership.workspace).filter(pk=document_id).first()
    if doc is None:
        raise NotFound()
    doc.delete()
    record(
        "knowledge.document.deleted",
        request=request,
        workspace=membership.workspace,
        document=str(document_id),
    )
    return Response(status=status.HTTP_204_NO_CONTENT)
