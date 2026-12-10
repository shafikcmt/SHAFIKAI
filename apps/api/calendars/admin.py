from django.contrib import admin

from .models import CalendarAccount


@admin.register(CalendarAccount)
class CalendarAccountAdmin(admin.ModelAdmin):
    # Tokens are never shown, even to staff.
    list_display = ["email", "workspace", "provider", "status", "created_at"]
    fields = ["workspace", "user", "provider", "email", "status", "last_error", "created_at"]
    readonly_fields = fields

    def has_add_permission(self, request) -> bool:
        return False
