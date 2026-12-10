from django.contrib import admin

from .models import Device, DeviceActivation


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ["name", "platform", "user", "workspace", "last_seen_at", "revoked_at"]
    list_filter = ["platform"]
    search_fields = ["name", "user__email"]
    exclude = ["token_hash"]
    readonly_fields = ["workspace", "user", "name", "platform", "last_seen_at"]


@admin.register(DeviceActivation)
class DeviceActivationAdmin(admin.ModelAdmin):
    list_display = ["user_code", "name", "platform", "status", "user", "expires_at"]
    list_filter = ["status"]
    exclude = ["device_code_hash"]
