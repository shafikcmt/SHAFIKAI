from django.urls import path

from . import api

urlpatterns = [
    path("devices/", api.device_list, name="device-list"),
    path("devices/<uuid:device_id>/revoke/", api.device_revoke, name="device-revoke"),
]
