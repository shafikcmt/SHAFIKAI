from django.urls import path

from . import api

urlpatterns = [
    path("calendar/", api.overview, name="calendar"),
    path("calendar/connect/", api.connect, name="calendar-connect"),
    path("calendar/accounts/<uuid:account_id>/", api.account_detail, name="calendar-account"),
    path("calendar/events/", api.create_event, name="calendar-events"),
]
