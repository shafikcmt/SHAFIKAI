from django.conf import settings
from django.db import models
from pgvector.django import HnswIndex, VectorField

from workspaces.models import WorkspaceScopedModel

EMBEDDING_DIM = 256


class MemoryItem(WorkspaceScopedModel):
    """Something the PA remembers about its user. Saved only after the user agrees."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    content = models.CharField(max_length=500)
    embedding = VectorField(dimensions=EMBEDDING_DIM)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["workspace", "user"]),
            HnswIndex(
                name="memory_embedding_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
        ]


class Note(WorkspaceScopedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, max_length=10000)

    class Meta:
        ordering = ["-updated_at"]
