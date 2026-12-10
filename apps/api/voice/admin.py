from django.contrib import admin

from .models import VoiceUsage


@admin.register(VoiceUsage)
class VoiceUsageAdmin(admin.ModelAdmin):
    list_display = ["workspace", "user", "seconds", "backend", "language", "created_at"]
    list_filter = ["backend"]
    readonly_fields = ["workspace", "user", "seconds", "backend", "language", "created_at"]

    def has_add_permission(self, request) -> bool:
        return False
