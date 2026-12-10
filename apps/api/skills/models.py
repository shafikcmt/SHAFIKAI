import uuid

from django.conf import settings
from django.db import models
from pgvector.django import VectorField

from memory.models import EMBEDDING_DIM
from workspaces.models import WorkspaceScopedModel


class SkillTemplate(models.Model):
    """A ready-made skill the platform admin publishes. Users copy it into their workspace."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=60)
    description = models.CharField(max_length=200, blank=True)
    triggers = models.JSONField(default=list, blank=True)
    steps = models.TextField(max_length=4000)
    allowed_tools = models.JSONField(default=list, blank=True)
    published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Skill(WorkspaceScopedModel):
    """Plain-language steps the PA follows when a trigger phrase is said, or on a schedule.

    A skill can only use its allowed tools, and those still follow the tool risk policy: read
    tools run, anything that writes or sends waits for the user's approval.
    """

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    name = models.CharField(max_length=60)
    description = models.CharField(max_length=200, blank=True)
    triggers = models.JSONField(default=list, blank=True)
    steps = models.TextField(max_length=4000)
    allowed_tools = models.JSONField(default=list, blank=True)
    enabled = models.BooleanField(default=True)
    schedule_hour = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Local hour to run daily; empty means no schedule."
    )
    timezone = models.CharField(max_length=64, default="Asia/Dhaka")
    last_run_on = models.DateField(null=True, blank=True)
    template = models.ForeignKey(
        SkillTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["workspace", "enabled"])]


class SampleReply(WorkspaceScopedModel):
    """Teach by example: how this user likes to answer a kind of message."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    situation = models.CharField(max_length=200)
    reply = models.TextField(max_length=2000)
    embedding = VectorField(dimensions=EMBEDDING_DIM)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "user"])]
