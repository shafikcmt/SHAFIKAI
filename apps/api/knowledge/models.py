from django.conf import settings
from django.db import models
from pgvector.django import HnswIndex, VectorField

from memory.models import EMBEDDING_DIM
from workspaces.models import WorkspaceScopedModel


class Document(WorkspaceScopedModel):
    """A file the workspace taught its PA. Only the extracted text is kept, never the file."""

    class Kind(models.TextChoices):
        PDF = "pdf", "PDF"
        DOCX = "docx", "Word"
        XLSX = "xlsx", "Excel"
        TXT = "txt", "Text"

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=8, choices=Kind.choices)
    size_bytes = models.PositiveIntegerField()
    chunk_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "-created_at"])]


class Chunk(WorkspaceScopedModel):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    position = models.PositiveIntegerField()
    text = models.TextField()
    embedding = VectorField(dimensions=EMBEDDING_DIM)

    class Meta:
        ordering = ["document", "position"]
        indexes = [
            models.Index(fields=["workspace", "document"]),
            HnswIndex(
                name="knowledge_chunk_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
        ]
