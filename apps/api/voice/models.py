import uuid

from django.conf import settings
from django.db import models


class VoiceEvent(models.Model):
    """Metering only. Audio is never stored; we keep seconds, provider and language."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace", on_delete=models.CASCADE, related_name="voice_events"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    kind = models.CharField(max_length=8)  # stt | tts
    provider = models.CharField(max_length=32)
    language = models.CharField(max_length=2)
    seconds = models.PositiveIntegerField()
    key_source = models.CharField(max_length=16)
    status = models.CharField(max_length=16, default="ok")  # ok | error
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["workspace", "created_at"])]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.kind} {self.seconds}s"
