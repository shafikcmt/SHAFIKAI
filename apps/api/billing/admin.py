from django.contrib import admin

from .models import CreditAccount, CreditLedgerEntry, Payment, Plan, Subscription, WebhookEvent


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "price_bdt_minor",
        "price_usd_minor",
        "daily_tokens",
        "monthly_tokens",
        "daily_messages",
        "monthly_credits",
        "is_active",
    )
    list_editable = ("price_bdt_minor", "price_usd_minor", "is_active")


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


for model in (Subscription, Payment, WebhookEvent, CreditAccount, CreditLedgerEntry):
    admin.site.register(model, ReadOnlyAdmin)
