"""Voice usage. Audio itself is never stored: it is sent to the speech-to-text backend and
dropped; only the length and the backend used are recorded, for plan limits."""

from django.conf import settings
from django.db import models

from workspaces.models import WorkspaceScopedModel


class VoiceUsage(WorkspaceScopedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    seconds = models.PositiveIntegerField()
    backend = models.CharField(max_length=32)
    language = models.CharField(max_length=8, blank=True)

    class Meta:
        indexes = [models.Index(fields=["workspace", "created_at"])]
