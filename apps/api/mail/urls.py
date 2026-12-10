from django.urls import path

from . import api

urlpatterns = [
    path("mail/mailboxes/", api.mailbox_list, name="mailboxes"),
    path("mail/connect/", api.connect, name="mail-connect"),
    path("mail/mailboxes/<uuid:mailbox_id>/", api.mailbox_detail, name="mailbox-detail"),
    path("mail/mailboxes/<uuid:mailbox_id>/sync/", api.mailbox_sync, name="mailbox-sync"),
    path("mail/messages/", api.message_list, name="mail-messages"),
    path("mail/messages/<uuid:message_id>/", api.message_detail, name="mail-message-detail"),
]
