from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils import timezone

from .models import Invite, User

admin.site.register(User, UserAdmin)


@admin.register(Invite)
class InviteAdmin(admin.ModelAdmin):
    """Read-only list + revoke. Create invites with `manage.py create_invite` (the code is shown once)."""

    list_display = ("email", "created_at", "expires_at", "used_at", "revoked_at")
    readonly_fields = [f.name for f in Invite._meta.fields]
    actions = ["revoke"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Revoke selected invites")
    def revoke(self, request, queryset):
        queryset.filter(used_at__isnull=True, revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
