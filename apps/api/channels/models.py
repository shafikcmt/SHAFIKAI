import uuid

from django.conf import settings
from django.db import models


class TelegramLink(models.Model):
    """A Telegram account linked to one workspace. A Telegram user can be linked only once."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace", on_delete=models.CASCADE, related_name="telegram_links"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="telegram_links"
    )
    telegram_user_id = models.BigIntegerField(unique=True)
    chat_id = models.BigIntegerField()
    username = models.CharField(max_length=64, blank=True)
    conversation = models.ForeignKey(
        "conversations.Conversation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["workspace", "created_at"])]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"@{self.username or self.telegram_user_id}"


class LinkCode(models.Model):
    """One-time code shown in the web app. Only a keyed hash is stored."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace", on_delete=models.CASCADE, related_name="+"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    code_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"link code ({'used' if self.used_at else 'open'})"


class TelegramUpdate(models.Model):
    """Idempotency: each Telegram update_id is processed at most once."""

    update_id = models.BigIntegerField(primary_key=True)
    status = models.CharField(max_length=16, default="processing")  # processing | done | failed
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"update {self.update_id} ({self.status})"


class EmailLog(models.Model):
    """One row per transactional email; the unique key makes sends idempotent."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    idempotency_key = models.CharField(max_length=160, unique=True)
    kind = models.CharField(max_length=32)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=16, default="sent")  # sending | sent | failed
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.kind} ({self.status})"
