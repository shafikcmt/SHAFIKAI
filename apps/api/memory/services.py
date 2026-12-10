from pgvector.django import CosineDistance

from workspaces.models import Workspace

from .embeddings import embed
from .models import MemoryItem, Note

MAX_DISTANCE = 0.75  # cosine distance; larger means unrelated


def mine(workspace: Workspace, user):
    return MemoryItem.objects.for_workspace(workspace).filter(user=user)


def save_memory(*, workspace: Workspace, user, content: str) -> MemoryItem:
    content = content.strip()[:500]
    return MemoryItem.objects.create(
        workspace=workspace, user=user, content=content, embedding=embed(content)
    )


def update_memory(item: MemoryItem, content: str) -> MemoryItem:
    item.content = content.strip()[:500]
    item.embedding = embed(item.content)
    item.save(update_fields=["content", "embedding", "updated_at"])
    return item


def recall(*, workspace: Workspace, user, query: str, limit: int = 5) -> list[MemoryItem]:
    """Closest memories for this user in this workspace only."""
    if not query.strip():
        return []
    return list(
        mine(workspace, user)
        .annotate(distance=CosineDistance("embedding", embed(query)))
        .filter(distance__lt=MAX_DISTANCE)
        .order_by("distance")[:limit]
    )


def search_notes(*, workspace: Workspace, user, query: str, limit: int = 5) -> list[Note]:
    notes = Note.objects.for_workspace(workspace).filter(user=user)
    if query.strip():
        notes = notes.filter(title__icontains=query) | notes.filter(body__icontains=query)
    return list(notes.order_by("-updated_at")[:limit])
