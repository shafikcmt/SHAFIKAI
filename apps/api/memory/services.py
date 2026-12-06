from pgvector.django import CosineDistance

from ai_gateway.embeddings import embed

from .models import MemoryItem, MemoryStatus


def add_memory(workspace, content: str, *, status=MemoryStatus.SAVED, source="user") -> MemoryItem:
    return MemoryItem.objects.create(
        workspace=workspace, content=content, embedding=embed(content), status=status, source=source
    )


def update_content(item: MemoryItem, content: str) -> MemoryItem:
    item.content = content
    item.embedding = embed(content)
    item.save(update_fields=["content", "embedding", "updated_at"])
    return item


def search(workspace, query: str, k: int = 3) -> list[MemoryItem]:
    """Retrieval is always scoped to the workspace and to SAVED (user-approved) memories."""
    return list(
        MemoryItem.objects.for_workspace(workspace)
        .filter(status=MemoryStatus.SAVED)
        .alias(distance=CosineDistance("embedding", embed(query)))
        .order_by("distance")[:k]
    )
