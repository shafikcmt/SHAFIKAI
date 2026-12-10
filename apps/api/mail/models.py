"""Connected mailboxes and the mail we synced from them.

Mail is personal: a mailbox and its messages belong to one user inside one workspace, and only
that user can see them. OAuth tokens are encrypted at rest. Disconnecting deletes the synced
mail (CASCADE) and revokes the token at the provider.
"""

from django.conf import settings
from django.db import models

from workspaces.models import WorkspaceScopedModel


class Mailbox(WorkspaceScopedModel):
    class Provider(models.TextChoices):
        GMAIL = "gmail", "Gmail / Google Workspace"
        OUTLOOK = "outlook", "Outlook / Microsoft 365"
        IMAP = "imap", "Other mail (IMAP/SMTP)"

    class Status(models.TextChoices):
        ACTIVE = "active", "Connected"
        NEEDS_RECONNECT = "needs_reconnect", "Needs reconnecting"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    provider = models.CharField(max_length=16, choices=Provider.choices)
    email = models.EmailField()
    refresh_token_encrypted = models.TextField(
        help_text="OAuth refresh token, or the app password for IMAP (encrypted)."
    )
    access_token_encrypted = models.TextField(blank=True)
    access_token_expires_at = models.DateTimeField(null=True, blank=True)
    scopes = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.ACTIVE)
    history_id = models.CharField(max_length=32, blank=True, help_text="Gmail sync cursor.")
    server_settings = models.JSONField(
        default=dict, blank=True, help_text="IMAP/SMTP hosts, ports and user name (no secrets)."
    )
    sync_cursor = models.TextField(
        blank=True, help_text="Provider sync link (Microsoft Graph delta link)."
    )
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "user", "provider", "email"], name="uniq_mailbox"
            ),
        ]


class MailMessage(WorkspaceScopedModel):
    mailbox = models.ForeignKey(Mailbox, on_delete=models.CASCADE, related_name="messages")
    provider_id = models.CharField(max_length=255)
    thread_id = models.CharField(max_length=255, blank=True)
    rfc_message_id = models.CharField(max_length=500, blank=True, help_text="For replies.")
    from_name = models.CharField(max_length=200, blank=True)
    from_email = models.CharField(max_length=320, blank=True)
    to = models.TextField(blank=True)
    cc = models.TextField(blank=True)
    subject = models.CharField(max_length=500, blank=True)
    snippet = models.CharField(max_length=500, blank=True)
    body_text = models.TextField(blank=True)
    received_at = models.DateTimeField()
    labels = models.JSONField(default=list)
    is_unread = models.BooleanField(default=False)

    class Meta:
        ordering = ["-received_at"]
        constraints = [
            models.UniqueConstraint(fields=["mailbox", "provider_id"], name="uniq_mail_message"),
        ]
        indexes = [models.Index(fields=["mailbox", "-received_at"])]


class MailDraft(WorkspaceScopedModel):
    """A reply written by the AI (or the user). Sent only when its owner presses Send.

    Reply headers are copied from the original message, so a draft still threads correctly
    after the original is pruned from the local copy.
    """

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    mailbox = models.ForeignKey(Mailbox, on_delete=models.CASCADE, related_name="drafts")
    reply_to = models.ForeignKey(
        MailMessage, null=True, blank=True, on_delete=models.SET_NULL, related_name="drafts"
    )
    thread_id = models.CharField(max_length=255, blank=True)
    in_reply_to = models.CharField(max_length=500, blank=True)
    to = models.TextField(blank=True)
    cc = models.TextField(blank=True)
    subject = models.CharField(max_length=500, blank=True)
    body = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    ai_written = models.BooleanField(default=False)
    sent_at = models.DateTimeField(null=True, blank=True)
    provider_id = models.CharField(max_length=255, blank=True)
    last_error = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-created_at"]
