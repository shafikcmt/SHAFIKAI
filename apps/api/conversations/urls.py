from django.urls import path

from . import views

urlpatterns = [
    path("", views.ConversationListView.as_view()),
    path("<uuid:cid>/", views.ConversationDetailView.as_view()),
    path("<uuid:cid>/messages/", views.SendMessageView.as_view()),
]
