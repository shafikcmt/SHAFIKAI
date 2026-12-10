from django.contrib import admin

from .models import CreditEntry, Payment, PlanPrice, Subscription, WebhookEvent


@admin.register(PlanPrice)
class PlanPriceAdmin(admin.ModelAdmin):
    list_display = ["plan", "currency", "provider", "amount_minor", "active"]
    list_filter = ["provider", "currency", "active"]


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ["workspace", "plan", "provider", "status", "current_period_end"]
    list_filter = ["status", "provider"]


class ReadOnlyAdmin(admin.ModelAdmin):
    """Payments, webhook events and credits are records of what happened: never edited."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "workspace", "provider", "amount_minor", "currency", "status"]
    list_filter = ["status", "provider", "currency"]


@admin.register(WebhookEvent)
class WebhookEventAdmin(ReadOnlyAdmin):
    list_display = ["received_at", "provider", "event_type", "result"]


@admin.register(CreditEntry)
class CreditEntryAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "workspace", "delta", "balance_after", "reason"]
