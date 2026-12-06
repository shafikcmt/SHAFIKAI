import uuid

from django.conf import settings
from django.db import models


class ProviderCredential(models.Model):
    """A workspace's own (BYOK) provider key. Encrypted at rest; never returned after save."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        "workspaces.Workspace", on_delete=models.CASCADE, related_name="credentials"
    )
    provider = models.CharField(max_length=32)
    encrypted_key = models.TextField()
    last4 = models.CharField(max_length=4)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace", "provider"], name="uniq_ws_provider")
        ]

    def __str__(self) -> str:
        return f"{self.provider} …{self.last4}"
