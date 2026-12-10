"""Connected calendars. Events are read live from the provider and not stored here.

Like mail, a calendar belongs to one user inside one workspace and only that user sees it.
"""

from django.conf import settings
from django.db import models

from workspaces.models import WorkspaceScopedModel


class CalendarAccount(WorkspaceScopedModel):
    class Provider(models.TextChoices):
        GOOGLE = "google", "Google Calendar"

    class Status(models.TextChoices):
        ACTIVE = "active", "Connected"
        NEEDS_RECONNECT = "needs_reconnect", "Needs reconnecting"

    service_label = "Google Calendar"  # used in error messages by the shared Google client

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    provider = models.CharField(max_length=16, choices=Provider.choices, default=Provider.GOOGLE)
    email = models.EmailField()
    refresh_token_encrypted = models.TextField()
    access_token_encrypted = models.TextField(blank=True)
    access_token_expires_at = models.DateTimeField(null=True, blank=True)
    scopes = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.ACTIVE)
    last_error = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "user", "provider", "email"], name="uniq_calendar_account"
            ),
        ]
