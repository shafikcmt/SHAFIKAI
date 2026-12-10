from django.urls import path

from . import api

urlpatterns = [
    path("", api.conversation_list, name="conversation-list"),
    path("<uuid:conversation_id>/", api.conversation_detail, name="conversation-detail"),
    path("<uuid:conversation_id>/messages/", api.send_message, name="conversation-send"),
    path(
        "<uuid:conversation_id>/messages/<uuid:message_id>/cancel/",
        api.cancel_message,
        name="conversation-cancel",
    ),
]
