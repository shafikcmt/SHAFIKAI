from django.db import transaction
from pgvector.django import CosineDistance

from memory.embeddings import embed
from usage.services import check_count_limit
from workspaces.models import Workspace

from .extract import ExtractError, chunk_text, extract_text, kind_for
from .models import Chunk, Document

MAX_DISTANCE = 0.8
MAX_CHUNKS = 400


def add_document(*, workspace: Workspace, user, filename: str, data: bytes) -> Document:
    """Extract, chunk and embed a file. Raises ExtractError or PlanLimitReached.

    The file itself is not stored: only its text chunks, so deleting the document removes
    everything the PA learned from it.
    """
    kind = kind_for(filename)
    text = extract_text(kind, data)
    pieces = chunk_text(text)[:MAX_CHUNKS]
    title = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1][:200]
    with transaction.atomic():
        Workspace.objects.select_for_update().get(pk=workspace.pk)
        check_count_limit(
            workspace,
            field="max_documents",
            current=Document.objects.for_workspace(workspace).count(),
            label="knowledge documents",
        )
        doc = Document.objects.create(
            workspace=workspace,
            uploaded_by=user,
            title=title,
            kind=kind,
            size_bytes=len(data),
            chunk_count=len(pieces),
        )
        Chunk.objects.bulk_create(
            Chunk(workspace=workspace, document=doc, position=i, text=t, embedding=embed(t))
            for i, t in enumerate(pieces)
        )
    return doc


def search(*, workspace: Workspace, query: str, limit: int = 4) -> list[Chunk]:
    """Closest chunks from this workspace's documents only."""
    if not query.strip():
        return []
    return list(
        Chunk.objects.for_workspace(workspace)
        .select_related("document")
        .annotate(distance=CosineDistance("embedding", embed(query)))
        .filter(distance__lt=MAX_DISTANCE)
        .order_by("distance")[:limit]
    )


def has_documents(workspace: Workspace) -> bool:
    return Document.objects.for_workspace(workspace).exists()


__all__ = ["ExtractError", "add_document", "has_documents", "search"]
