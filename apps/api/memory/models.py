import uuid

from django.conf import settings
from django.db import models
from pgvector.django import VectorField


class MemoryStatus(models.TextChoices):
    PROPOSED = "proposed"  # suggested by the agent, awaiting the user
    SAVED = "saved"


class MemoryQuerySet(models.QuerySet):
    def for_workspace(self, workspace):
        return self.filter(workspace=workspace)


class MemoryItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace", on_delete=models.CASCADE, related_name="memories"
    )
    content = models.TextField(max_length=2000)
    embedding = VectorField(dimensions=settings.EMBEDDING_DIM)
    status = models.CharField(
        max_length=16, choices=MemoryStatus.choices, default=MemoryStatus.SAVED
    )
    source = models.CharField(max_length=16, default="user")  # user | agent
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = MemoryQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["workspace", "created_at"])]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.content[:40]
