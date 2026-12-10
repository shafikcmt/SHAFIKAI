from django.urls import path

from . import api

urlpatterns = [path("overview/", api.overview, name="platform-overview")]
