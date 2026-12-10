from django.urls import path

from . import api

urlpatterns = [
    path("reminders/", api.reminder_list, name="reminders"),
    path("reminders/<uuid:reminder_id>/", api.reminder_detail, name="reminder-detail"),
    path("digest/", api.digest, name="digest"),
]
