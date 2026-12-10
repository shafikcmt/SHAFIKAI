from django.conf import settings
from django.db import models

from workspaces.models import WorkspaceScopedModel


class Device(WorkspaceScopedModel):
    """A desktop app signed in for one person in one workspace. Only a hash of its token is
    kept; revoking it stops the token at once."""

    class Platform(models.TextChoices):
        WINDOWS = "windows", "Windows"
        MACOS = "macos", "macOS"
        LINUX = "linux", "Linux"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=64)
    platform = models.CharField(max_length=16, choices=Platform.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} ({self.platform})"

    @property
    def active(self) -> bool:
        return self.revoked_at is None


class DeviceActivation(models.Model):
    """A pending sign-in from the desktop app (OAuth 2.0 device flow, RFC 8628).

    The app shows a short user code and opens the browser; the person approves it on the web
    while logged in; the app then trades its secret device code for a device token, once.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for the user"
        APPROVED = "approved", "Approved"
        DENIED = "denied", "Denied"
        USED = "used", "Token issued"

    id = models.BigAutoField(primary_key=True)
    device_code_hash = models.CharField(max_length=64, unique=True)
    user_code = models.CharField(max_length=9, db_index=True)
    name = models.CharField(max_length=64)
    platform = models.CharField(max_length=16, choices=Device.Platform.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    workspace = models.ForeignKey(
        "workspaces.Workspace", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    last_polled_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user_code} ({self.status})"
