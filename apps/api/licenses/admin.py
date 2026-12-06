from django.contrib import admin

from .models import Device


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("name", "workspace", "user", "platform", "created_at", "revoked_at")
    readonly_fields = ("token_hash",)
