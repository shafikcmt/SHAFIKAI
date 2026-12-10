from django.urls import path

from . import api

urlpatterns = [
    path("voice/", api.status_view, name="voice-status"),
    path("voice/transcribe/", api.transcribe, name="voice-transcribe"),
]
