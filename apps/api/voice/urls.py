from django.urls import path

from . import views

urlpatterns = [
    path("voice/transcribe/", views.TranscribeView.as_view()),
    path("voice/speak/", views.SpeakView.as_view()),
    path("voice/usage/", views.VoiceUsageView.as_view()),
]
