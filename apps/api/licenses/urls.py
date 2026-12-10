from django.urls import path

from . import api

urlpatterns = [
    path("start/", api.start, name="device-start"),
    path("token/", api.token, name="device-token"),
    path("activate/", api.activate, name="device-activate"),
    path("self/", api.device_self, name="device-self"),
]
