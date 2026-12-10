from django.contrib import admin

from .models import Skill, SkillTemplate


@admin.register(SkillTemplate)
class SkillTemplateAdmin(admin.ModelAdmin):
    list_display = ["name", "published", "created_at"]
    list_filter = ["published"]


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    # Steps can hold private business details, so the list shows only names.
    list_display = ["name", "workspace", "enabled", "schedule_hour"]
    fields = ["name", "workspace", "enabled", "schedule_hour"]
    readonly_fields = fields
