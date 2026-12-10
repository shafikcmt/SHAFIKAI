from django.contrib import admin

from .models import Mailbox


@admin.register(Mailbox)
class MailboxAdmin(admin.ModelAdmin):
    # Tokens and mail content are never shown in admin.
    list_display = ["email", "provider", "status", "workspace", "last_synced_at"]
    fields = ["email", "provider", "status", "workspace", "last_synced_at", "last_error"]
    readonly_fields = fields
