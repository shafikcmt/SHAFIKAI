from django.contrib import admin

from .models import AIModel, ProviderCredential


@admin.register(AIModel)
class AIModelAdmin(admin.ModelAdmin):
    list_display = [
        "key",
        "display_name",
        "vendor",
        "allow_platform_key",
        "private_data_ok",
        "enabled",
    ]
    list_filter = ["vendor", "enabled"]


@admin.register(ProviderCredential)
class ProviderCredentialAdmin(admin.ModelAdmin):
    # The encrypted key is never shown, even to staff.
    list_display = ["workspace", "vendor", "last4", "last_test_ok", "created_at"]
    fields = ["workspace", "vendor", "label", "last4", "last_tested_at", "last_test_ok"]
    readonly_fields = fields

    def has_add_permission(self, request) -> bool:
        return False
