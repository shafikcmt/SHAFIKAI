from django.contrib import admin

from .models import DigestSetting, Reminder

admin.site.register(Reminder)
admin.site.register(DigestSetting)
