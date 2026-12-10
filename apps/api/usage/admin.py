from django.contrib import admin

from .models import Plan, UsageEvent, WorkspacePlan


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "daily_token_limit", "monthly_token_limit", "is_default"]


@admin.register(WorkspacePlan)
class WorkspacePlanAdmin(admin.ModelAdmin):
    list_display = ["workspace", "plan", "updated_at"]


@admin.register(UsageEvent)
class UsageEventAdmin(admin.ModelAdmin):
    list_display = [
        "created_at",
        "workspace",
        "model_key",
        "key_source",
        "input_tokens",
        "output_tokens",
        "cost_micros",
        "outcome",
    ]
    list_filter = ["key_source", "outcome", "purpose"]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
