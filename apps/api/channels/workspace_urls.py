from django.urls import path

from . import views

urlpatterns = [
    path("telegram/", views.TelegramStatusView.as_view()),
    path("telegram/link-code/", views.LinkCodeView.as_view()),
    path("telegram/<uuid:link_id>/", views.UnlinkView.as_view()),
]
