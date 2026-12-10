from django.contrib import admin

from .models import AgentRun, Approval, Persona

admin.site.register(Persona)


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    list_display = ["created_at", "workspace", "status", "steps", "tokens", "cost_micros"]
    list_filter = ["status"]


@admin.register(Approval)
class ApprovalAdmin(admin.ModelAdmin):
    list_display = ["created_at", "workspace", "tool", "risk", "status"]
    list_filter = ["status", "tool"]
